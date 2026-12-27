"""Full workflow in a real browser, across all three roles.

Skipped unless E2E_URL is set. Both servers must be running with demo data:
    pip install playwright && playwright install chromium
    E2E_URL=http://localhost:5173 pytest tests/e2e
"""
import io
import os
import re
import uuid

import pytest

URL = os.environ.get("E2E_URL")
if not URL:
    pytest.skip("E2E_URL is not set", allow_module_level=True)
sync_api = pytest.importorskip("playwright.sync_api")
from reportlab.pdfgen import canvas  # noqa: E402

expect = sync_api.expect
DEMO = os.environ.get("E2E_PASSWORD", "VendorShield-Demo-2026")
NEW_PASSWORD = "Browser-Test-Pass-9"


def pdf(*lines):
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for i, line in enumerate(lines):
        c.drawString(40, 780 - i * 30, line)
    c.save()
    return buf.getvalue()


@pytest.fixture
def browser():
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("E2E_CHROME") or None)
        yield b
        b.close()


def sign_in(browser, email, password=DEMO):
    page = browser.new_context(accept_downloads=True).new_page()
    page.problems = []
    page.on("pageerror", lambda e: page.problems.append(str(e)))
    page.goto(f"{URL}/login")
    page.get_by_label("Email").fill(email)
    page.get_by_label("Password").fill(password)
    page.get_by_role("button", name="Sign in").click()
    return page


def test_full_assessment(browser):
    tag = uuid.uuid4().hex[:6]
    company, email = f"Browser Test {tag}", f"user-{tag}@browsertest.example"

    # Admin: add a vendor, give it an account, assign an assessment
    admin = sign_in(browser, "admin@vendorshield.example")
    expect(admin.get_by_role("heading", name="Dashboard")).to_be_visible()
    admin.goto(f"{URL}/vendors")
    admin.get_by_role("button", name="Add vendor").click()
    form = admin.get_by_role("dialog")
    form.get_by_label("Company name").fill(company)
    form.get_by_label("Contact person").fill("Tess Tester")
    form.get_by_label("Email").fill(email)
    form.get_by_label("Industry").fill("Software")
    form.get_by_role("button", name="Add vendor").click()
    expect(admin.get_by_role("heading", name=company)).to_be_visible()
    admin.get_by_role("button", name="Assign assessment").click()
    admin.get_by_role("dialog").get_by_role("button", name="Assign assessment").click()
    expect(admin.get_by_role("table").first).to_contain_text("Assigned")
    vendor_url = admin.url
    admin.goto(f"{URL}/users")
    admin.get_by_role("button", name="Add user").click()
    form = admin.get_by_role("dialog")
    form.get_by_label("Full name").fill("Tess Tester")
    form.get_by_label("Email").fill(email)
    form.get_by_label("Role").select_option("vendor")
    form.get_by_label("Vendor company").select_option(label=company)
    form.get_by_role("button", name="Add user").click()
    temporary = form.locator("dd").nth(1).inner_text()

    # Vendor: forced password change, upload, questionnaire
    vendor = sign_in(browser, email, temporary)
    expect(vendor.get_by_role("heading", name="Set a new password")).to_be_visible()
    vendor.get_by_label("Current password").fill(temporary)
    vendor.get_by_label("New password", exact=True).fill(NEW_PASSWORD)
    vendor.get_by_label("Repeat new password").fill(NEW_PASSWORD)
    vendor.get_by_role("button", name="Change password").click()
    expect(vendor.get_by_role("heading", name=company)).to_be_visible()

    vendor.goto(f"{URL}/documents")
    upload = vendor.get_by_label("PDF file")
    vendor.locator("form").get_by_label("Document type").select_option("access_control_policy")
    upload.set_input_files({"name": "fake.pdf", "mimeType": "application/pdf", "buffer": b"<html>not a pdf</html>"})
    vendor.get_by_role("button", name="Upload document").click()
    expect(vendor.get_by_role("alert")).to_contain_text("not a PDF")
    upload.set_input_files({"name": "Access Policy.pdf", "mimeType": "application/pdf",
                            "buffer": pdf("Multi-factor authentication is enforced for every workforce account.")})
    vendor.get_by_role("button", name="Upload document").click()
    expect(vendor.get_by_role("table")).to_contain_text("Access Policy.pdf")
    vendor.get_by_role("button", name="Preview").click()
    expect(vendor.locator("dialog iframe")).to_have_attribute("src", re.compile("^blob:"))
    vendor.get_by_role("button", name="Close").click()

    vendor.goto(f"{URL}/questionnaires")
    vendor.get_by_role("table").get_by_role("link").click()
    first = vendor.locator("fieldset").first
    first.get_by_text("Yes", exact=True).click()
    expect(vendor.get_by_text("All changes saved")).to_be_visible()
    vendor.reload()
    expect(vendor.locator("fieldset").first.get_by_label("Yes", exact=True)).to_be_checked()
    vendor.get_by_role("button", name="Submit", exact=True).click()
    expect(vendor.get_by_text("Choose an answer").first).to_be_visible()
    for row in vendor.locator("fieldset").all():
        row.get_by_text("Yes", exact=True).click()
    vendor.get_by_role("button", name="Submit", exact=True).click()  # last answers are still unsaved here, on purpose
    vendor.get_by_role("dialog").get_by_role("button", name="Submit questionnaire").click()
    expect(vendor.get_by_text("Submitted. A security analyst")).to_be_visible()

    # Analyst: analyse, decide, complete, share
    analyst = sign_in(browser, "analyst@vendorshield.example")
    expect(analyst.get_by_role("heading", name="Dashboard")).to_be_visible()
    analyst.goto(vendor_url)
    analyst.get_by_role("link", name=re.compile("Security assessment")).click()
    expect(analyst.get_by_role("heading", name="Ready for analysis").or_(analyst.get_by_text("Ready for analysis"))).to_be_visible()
    assessment_url = analyst.url
    analyst.get_by_role("button", name="Run analysis").first.click()
    expect(analyst.get_by_text("Simulated analysis", exact=True)).to_be_visible()
    expect(analyst.get_by_text("Risk score out of 100, provisional")).to_be_visible()
    analyst.get_by_role("button", name=re.compile("^Data Encryption")).click()
    analyst.get_by_label("Validated status").select_option("implemented")
    analyst.get_by_label("Reason for the change").fill("Shown in a screen share")
    analyst.get_by_role("button", name="Save changed status").click()
    expect(analyst.get_by_role("button", name=re.compile("^Data Encryption"))).to_contain_text("Validated")
    analyst.get_by_role("button", name="Confirm remaining controls").click()
    approve = analyst.get_by_role("button", name="Approve", exact=True)
    while n := approve.count():
        approve.first.click()
        expect(approve).to_have_count(n - 1)
    analyst.get_by_role("button", name="Complete assessment").click()
    analyst.get_by_role("dialog").get_by_label("Summary for the report").fill("Checked in the browser test.")
    analyst.get_by_role("dialog").get_by_role("button", name="Complete assessment").click()
    expect(analyst.get_by_text("Checked in the browser test.")).to_be_visible()

    vendor.goto(assessment_url)
    expect(vendor.get_by_role("alert")).to_contain_text("not been shared")
    analyst.get_by_role("button", name="Share with vendor").click()
    expect(analyst.get_by_role("button", name="Stop sharing")).to_be_visible()
    vendor.goto(f"{URL}/reports")
    with vendor.expect_download() as d:
        vendor.get_by_role("button", name="Download PDF").click()
    assert d.value.suggested_filename.endswith("-risk-report-v1.pdf")
    with open(d.value.path(), "rb") as f:
        assert f.read(5) == b"%PDF-"

    # Vendor isolation from the address bar, then sign out
    other = sign_in(browser, "vendor@cobaltridge.example")
    expect(other.get_by_role("heading", name="Cobalt Ridge Hosting")).to_be_visible()
    other.goto(assessment_url)
    expect(other.get_by_role("alert")).to_contain_text("not found")
    other.goto(f"{URL}/users")
    expect(other.get_by_text("You do not have access to this page")).to_be_visible()
    other.get_by_role("button", name="Sign out").click()
    expect(other.get_by_role("heading", name="Sign in")).to_be_visible()
    other.go_back()
    expect(other.get_by_role("heading", name="Sign in")).to_be_visible()

    admin.goto(f"{URL}/audit-logs")
    admin.get_by_label("Event").select_option("access.denied")
    expect(admin.get_by_role("table")).to_contain_text("belongs to another vendor")
    for page in (admin, vendor, analyst, other):
        assert page.problems == []
