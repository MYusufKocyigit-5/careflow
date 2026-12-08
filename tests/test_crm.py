from datetime import date

import pytest

from app import crm, hat
from tests.conftest import saat


def test_sla_mesai_ici_15_dakika():
    assert crm.sla_son_tarih(saat(8, 10, 0)) == saat(8, 10, 15)


def test_sla_mesai_oncesi_ve_sonrasi():
    assert crm.sla_son_tarih(saat(8, 7, 30)) == saat(8, 9, 15)
    assert crm.sla_son_tarih(saat(8, 22, 0)) == saat(9, 9, 15)


def test_sla_pazar_gelen_pazartesiye_kayar():
    # 13 Aralık 2026 pazar
    assert crm.sla_son_tarih(saat(13, 11, 0)) == saat(14, 9, 15)


def test_sla_ihlalleri_listesi(con):
    yanitsiz = hat.gelen_mesaji_isle(con, "whatsapp", "905550000001", "randevu", an=saat(8, 10))
    yanitli = hat.gelen_mesaji_isle(con, "whatsapp", "905550000002", "randevu", an=saat(8, 10))
    hat.taslak_onayla(con, yanitli["taslak_id"], "ayse", an=saat(8, 10, 5))
    ihlaller = crm.sla_ihlalleri(con, an=saat(8, 10, 30))
    assert [i["lead_id"] for i in ihlaller] == [yanitsiz["lead_id"]]
    assert ihlaller[0]["gecikme_dk"] == 15
    assert crm.sla_ihlalleri(con, an=saat(8, 10, 10)) == []


def test_asama_gecersizse_hata(con):
    ozet = hat.gelen_mesaji_isle(con, "whatsapp", "905550000001", "randevu", an=saat(8, 10))
    with pytest.raises(ValueError):
        crm.asama_degistir(con, ozet["lead_id"], "uydurma", "personel:ayse")


def test_asama_degisimi_notiona_dry_run_yazar(con):
    ozet = hat.gelen_mesaji_isle(con, "whatsapp", "905550000001", "randevu", an=saat(8, 10))
    hat.asama_guncelle(con, ozet["lead_id"], "konsultasyon", "personel:ayse", an=saat(8, 11))
    assert crm.lead_getir(con, ozet["lead_id"])["asama"] == "konsultasyon"
    assert con.execute("SELECT COUNT(*) FROM gonderimler WHERE hedef = 'notion'").fetchone()[0] == 1


def test_takip_1_7_30_gun_ve_tekrar_gondermez(con):
    ozet = hat.gelen_mesaji_isle(con, "whatsapp", "905550000001", "randevu", an=saat(1, 10))
    hat.asama_guncelle(con, ozet["lead_id"], "operasyon", "personel:ayse", an=saat(1, 11),
                       operasyon_tarihi=date(2026, 12, 1).isoformat())
    assert crm.takip_bugun(con, an=saat(2, 9))[0]["sablon"] == "takip_1_gun"
    assert crm.takip_bugun(con, an=saat(3, 9)) == []
    bugun = crm.takip_bugun(con, an=saat(8, 9))
    assert bugun[0]["sablon"] == "takip_7_gun"
    hat.sablon_gonder(con, ozet["lead_id"], "takip_7_gun", "n8n", an=saat(8, 9, 1))
    assert crm.takip_bugun(con, an=saat(8, 15)) == []  # aynı gün ikinci kez listelenmez


def test_metrikler_bos_veritabaninda(con):
    m = crm.metrikler(con)
    assert m["acik_lead"] == 0 and m["medyan_ilk_yanit_dk"] is None
    assert set(m["asama_dagilimi"]) == set(crm.ASAMALAR)
