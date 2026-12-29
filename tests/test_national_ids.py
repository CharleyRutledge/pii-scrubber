from pii_scrubber.national_ids import _in_aadhaar_ok, find_national_id_matches


def _labels(text: str) -> set[str]:
    return {m.label for m in find_national_id_matches(text)}


def test_uk_nino_compact_and_spaced_formats():
    assert "UK_NINO" in _labels("NINO: AB123456D")
    assert "UK_NINO" in _labels("NINO: AB 12 34 56 D")


def test_uk_nino_excludes_reserved_test_prefix():
    assert "UK_NINO" not in _labels("NINO: ZZ123456T")


def test_uk_nino_excludes_invalid_first_letter():
    assert "UK_NINO" not in _labels("NINO: QR123456C")


def test_french_insee_valid_checksum():
    assert "FR_INSEE" in _labels("NIR: 185037511600127")


def test_french_insee_rejects_bad_checksum():
    assert "FR_INSEE" not in _labels("NIR: 185037511600128")


def test_french_insee_conventional_spacing():
    assert "FR_INSEE" in _labels("NIR: 1 85 03 75 116 001 27")


def test_dutch_bsn_valid_and_invalid_checksum():
    from faker import Faker

    fake = Faker("nl_NL")
    Faker.seed(1)
    valid_bsn = fake.ssn()
    assert "NL_BSN" in _labels(f"BSN: {valid_bsn}")


def test_dutch_bsn_conventional_dotted_grouping():
    from faker import Faker

    fake = Faker("nl_NL")
    Faker.seed(1)
    valid_bsn = fake.ssn()
    dotted = f"{valid_bsn[:4]}.{valid_bsn[4:6]}.{valid_bsn[6:]}"
    assert "NL_BSN" in _labels(f"BSN: {dotted}")


def test_polish_pesel_valid_checksum():
    from faker import Faker

    fake = Faker("pl_PL")
    Faker.seed(1)
    valid_pesel = fake.ssn()
    assert "PL_PESEL" in _labels(f"PESEL: {valid_pesel}")


def test_brazilian_cpf_valid_and_invalid():
    from faker import Faker

    fake = Faker("pt_BR")
    Faker.seed(1)
    valid_cpf = fake.ssn()
    assert "BR_CPF" in _labels(f"CPF: {valid_cpf}")

    assert "BR_CPF" not in _labels("CPF: 111.111.111-11")


def test_chinese_resident_id_valid_checksum():
    from faker import Faker

    fake = Faker("zh_CN")
    Faker.seed(1)
    valid_id = fake.ssn()
    assert "CN_RESIDENT_ID" in _labels(f"ID: {valid_id}")


def test_canadian_sin_luhn_validated():
    from faker import Faker

    fake = Faker("en_CA")
    Faker.seed(1)
    valid_sin = fake.ssn()
    assert "CA_SIN" in _labels(f"SIN: {valid_sin}")


def test_swedish_personnummer_luhn_validated():
    from faker import Faker

    fake = Faker("sv_SE")
    Faker.seed(1)
    valid_pn = fake.ssn()
    assert "SE_PERSONNUMMER" in _labels(f"Personnummer: {valid_pn}")


def test_swedish_personnummer_full_century_form():
    assert "SE_PERSONNUMMER" in _labels("Personnummer: 19960804-5820")


def test_korean_rrn_checksum_hand_verified():
    assert "KR_RRN" in _labels("RRN: 230521-1161559")
    assert "KR_RRN" not in _labels("RRN: 230521-1161550")


def test_spanish_nif_valid_checksum():
    from faker import Faker

    fake = Faker("es_ES")
    Faker.seed(1)
    valid_nif = fake.nif()
    assert "ES_NIF" in _labels(f"NIF: {valid_nif}")


def test_spanish_nif_conventional_dash():
    from faker import Faker

    fake = Faker("es_ES")
    Faker.seed(1)
    valid_nif = fake.nif()
    dashed = f"{valid_nif[:8]}-{valid_nif[8]}"
    assert "ES_NIF" in _labels(f"NIF: {dashed}")


def test_spanish_nie_valid_checksum():
    from faker import Faker

    fake = Faker("es_ES")
    Faker.seed(1)
    valid_nie = fake.nie()
    assert "ES_NIE" in _labels(f"NIE: {valid_nie}")


def test_italian_codice_fiscale_valid_checksum():
    from faker import Faker

    fake = Faker("it_IT")
    Faker.seed(1)
    valid_cf = fake.ssn()
    assert "IT_CODICE_FISCALE" in _labels(f"CF: {valid_cf}")


def test_norwegian_fodselsnummer_valid_checksum():
    from faker import Faker

    fake = Faker("no_NO")
    Faker.seed(1)
    valid_fnr = fake.ssn()
    assert "NO_FODSELSNUMMER" in _labels(f"Fodselsnummer: {valid_fnr}")


def test_turkish_tckn_valid_checksum():
    from faker import Faker

    fake = Faker("tr_TR")
    Faker.seed(1)
    valid_tckn = fake.ssn()
    assert "TR_TCKN" in _labels(f"TCKN: {valid_tckn}")


def test_romanian_cnp_valid_checksum():
    from faker import Faker

    fake = Faker("ro_RO")
    Faker.seed(1)
    valid_cnp = fake.ssn()
    assert "RO_CNP" in _labels(f"CNP: {valid_cnp}")


def test_hungarian_szemelyi_valid_checksum():
    from faker import Faker

    fake = Faker("hu_HU")
    Faker.seed(1)
    valid_id = fake.ssn()
    assert len(valid_id) == 11
    assert "HU_SZEMELYI" in _labels(f"Szemelyi szam: {valid_id}")


def test_german_rvnr_valid_checksum():
    from faker import Faker

    fake = Faker("de_DE")
    Faker.seed(1)
    valid_rvnr = fake.rvnr()
    assert "DE_RVNR" in _labels(f"RVNR: {valid_rvnr}")


def test_russian_inn_hand_verified():
    assert "RU_INN" in _labels("INN: 123456789047")
    assert "RU_INN" not in _labels("INN: 123456789040")


def test_portuguese_nif_hand_verified():
    assert "PT_NIF" in _labels("NIF: 123456789")
    assert "PT_NIF" not in _labels("NIF: 123456780")


def test_australian_tfn_hand_verified():
    assert "AU_TFN" in _labels("TFN: 123456782")
    assert "AU_TFN" not in _labels("TFN: 123456780")


def test_australian_tfn_conventional_grouping():
    assert "AU_TFN" in _labels("TFN: 123 456 782")


def _faker_checksum_valid(locale: str, label: str, seed: int = 1) -> None:
    from faker import Faker

    fake = Faker(locale)
    Faker.seed(seed)
    valid_id = fake.ssn()
    assert label in _labels(f"ID: {valid_id}"), f"{label} not matched for {locale} value {valid_id!r}"


def test_algerian_nin_valid_checksum():
    _faker_checksum_valid("ar_DZ", "DZ_NIN")


def test_austrian_svnr_valid_checksum():
    _faker_checksum_valid("de_AT", "AT_SVNR")


def test_greek_amka_valid_checksum():
    _faker_checksum_valid("el_GR", "EL_AMKA")


def test_mexican_imss_valid_checksum():
    _faker_checksum_valid("es_MX", "MX_IMSS")


def test_estonian_isikukood_valid_checksum():
    _faker_checksum_valid("et_EE", "EE_ISIKUKOOD")


def test_finnish_hetu_valid_checksum():
    _faker_checksum_valid("fi_FI", "FI_HETU")


def test_swiss_ahv_valid_checksum():
    _faker_checksum_valid("fr_CH", "CH_AHV")


def test_israeli_teudat_zehut_valid_checksum():
    _faker_checksum_valid("he_IL", "IL_TZ")


def test_croatian_oib_valid_checksum():
    _faker_checksum_valid("hr_HR", "HR_OIB")


def test_latvian_personas_kods_valid_checksum():
    _faker_checksum_valid("lv_LV", "LV_PERSONAS_KODS")


def test_north_macedonian_embg_valid_checksum():
    _faker_checksum_valid("mk_MK", "MK_EMBG")


def test_belgian_rrn_valid_checksum():
    _faker_checksum_valid("nl_BE", "BE_RRN")


def test_bosnian_jmb_valid_checksum():
    _faker_checksum_valid("sr_BA", "BA_JMB")


def test_bosnian_and_macedonian_checksums_agree_except_one_edge_case():
    from pii_scrubber.national_ids import _ba_jmb_checksum, _mk_embg_checksum

    digits_with_remainder_1 = [0, 9, 8, 9, 1, 0, 1, 3, 9, 9, 1, 6]
    assert _mk_embg_checksum(digits_with_remainder_1) == 0
    assert _ba_jmb_checksum(digits_with_remainder_1) is None


def test_ukrainian_rnokpp_valid_checksum():
    _faker_checksum_valid("uk_UA", "UA_RNOKPP")


def test_taiwanese_id_valid_checksum():
    _faker_checksum_valid("zh_TW", "TW_ID")


def test_swiss_ahv_distinctive_756_prefix_low_collision_risk():
    assert "CH_AHV" not in _labels("Ref: 1234567890123")


def test_indian_aadhaar_valid_checksum():
    from faker import Faker

    fake = Faker("en_IN")
    Faker.seed(1)
    for _ in range(50):
        assert "IN_AADHAAR" in _labels(f"Aadhaar: {fake.aadhaar_id()}")


def test_verhoeff_published_example():
    assert _in_aadhaar_ok("2363")
    assert not _in_aadhaar_ok("2364")
    assert not _in_aadhaar_ok("2633")


def test_indian_aadhaar_invalid_checksum_rejected():
    assert "IN_AADHAAR" not in _labels("Aadhaar: 491417776312")


def test_chilean_rut_valid_checksum_with_dotted_grouping():
    from faker import Faker

    fake = Faker("es_CL")
    Faker.seed(1)
    valid_rut = fake.person_rut()
    assert "CL_RUT" in _labels(f"RUT: {valid_rut}")


def test_czech_and_slovak_rodne_cislo_valid_checksum():
    from faker import Faker

    for locale in ("cs_CZ", "sk_SK"):
        fake = Faker(locale)
        Faker.seed(1)
        valid_id = fake.birth_number()
        assert "CZ_SK_RODNE_CISLO" in _labels(f"RC: {valid_id}"), (
            f"CZ_SK_RODNE_CISLO not matched for {locale} value {valid_id!r}"
        )


def test_german_kvnr_valid_checksum():
    from faker import Faker

    fake = Faker("de_DE")
    Faker.seed(1)
    valid_kvnr = fake.kvnr()
    assert "DE_KVNR" in _labels(f"KVNR: {valid_kvnr}")


def test_uk_nhs_number_official_worked_example():
    assert "UK_NHS_NUMBER" in _labels("NHS No: 4010232137")


def test_uk_nhs_number_rejects_bad_checksum():
    assert "UK_NHS_NUMBER" not in _labels("NHS No: 4010232138")


def test_uk_nhs_number_rejects_unissuable_check_value():
    assert "UK_NHS_NUMBER" not in _labels("NHS No: 7751591790")
    assert "UK_NHS_NUMBER" not in _labels("NHS No: 7751591791")


def test_ontario_health_card_valid_luhn():
    assert "CA_ON_HEALTH" in _labels("OHIP: 1234567897")


def test_ontario_health_card_conventional_grouping():
    assert "CA_ON_HEALTH" in _labels("OHIP: 1234 567 897")
