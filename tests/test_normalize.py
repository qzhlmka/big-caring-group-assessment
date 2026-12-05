from npra.normalize import (
    is_valid_reg_no, join_cell, normalize_category, normalize_status, parse_date, parse_meeting_date, tidy_hyphens,
)


def test_join_cell_spaces_and_hyphens():
    assert join_cell("ZUELLIG PHARMA SDN.\nBHD.") == "ZUELLIG PHARMA SDN. BHD."
    assert join_cell("RE-\nREGISTRATION\n(RENEWAL)") == "RE-REGISTRATION (RENEWAL)"
    assert join_cell(None) == ""


def test_tidy_hyphens():
    assert tidy_hyphens("VETERINARY - SCHEDULED POISON") == "VETERINARY-SCHEDULED POISON"


def test_parse_date_both_formats():
    assert parse_date("31-01-2025") == "2025-01-31"
    assert parse_date("30/9/2023") == "2023-09-30"
    assert parse_date("9/7/2024") == "2024-07-09"
    assert parse_date("31-02-2025") is None
    assert parse_date("") is None


def test_meeting_date_malay_months():
    assert parse_meeting_date("TARIKH MESYUARAT : 16 JANUARI 2025") == "2025-01-16"
    assert parse_meeting_date("Tarikh Mesyuarat : 4 Disember 2025") == "2025-12-04"
    assert parse_meeting_date("TARIKH MESYUARAT : 6 OGOS 2026") == "2026-08-06"


def test_status_wording_drift_maps_to_same_value():
    assert normalize_status("RE- REGISTRATION (RENEWAL)") == "RENEWAL"
    assert normalize_status("RENEWAL (RE-\nREGISTRATION)") == "RENEWAL"
    assert normalize_status("COH APPROVE") == "CHANGE_OF_HOLDER"
    assert normalize_status("COS - Approved") == "CHANGE_OF_SITE"
    assert normalize_status("NEW PRODUCT APPROVED") == "NEW_PRODUCT"
    assert normalize_status("something else") == "UNKNOWN"


def test_excel_serial_dates_from_dca418():
    # Serial 45658 is 2025-01-01; DCA418 row 21 is a 5-year registration.
    assert parse_date("45658") == "2025-01-01"
    assert parse_date("45784") == "2025-05-07"
    assert parse_date("47610") == "2030-05-07"
    assert parse_date("12345") is None  # out of plausible range


def test_dca418_product_approved_wording():
    assert normalize_status("PRODUCT APPROVED") == "NEW_PRODUCT"
    assert normalize_status("NEW PRODUCT APPROVED (PROSEDUR EDARAN 16 JUN 2025)") == "NEW_PRODUCT"


def test_category_mid_word_breaks_collapse():
    for broken in ["BIOLOGICS-BIOLOGICAL/BIOTECH/BIOS IMILAR",
                   "BIOLOGICS-BIOLOGICAL/BIO TECH/BIOSIMILA R"]:
        assert normalize_category(broken) == "BIOLOGICS-BIOLOGICAL/BIOTECH/BIOSIMILAR"
    assert normalize_category("VETERINARY-INNOVATOR/ NCE") == "VETERINARY-INNOVATOR/NCE"
    assert normalize_category("SOMETHING NEW") == "SOMETHING NEW"


def test_cid_artifact_removed():
    assert join_cell("NON PRESCRIPTION-FULL(cid:9)") == "NON PRESCRIPTION-FULL"


def test_reg_no_shape():
    assert is_valid_reg_no("MAL15045161AZ")
    assert is_valid_reg_no("MAL22036027N")
    assert not is_valid_reg_no("2008102676064")
