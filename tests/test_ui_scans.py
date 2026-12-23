"""The scan viewer, used as a doctor would."""
import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QPushButton

from meddesk.patients import get_patient
from meddesk.scans import list_scans, load_scan
from meddesk.ui import patients_page
from meddesk.ui.scan_dialog import ScanDialog
from meddesk.ui.workspace import Workspace
from meddesk.users import log_in
from tests.test_ui import application  # noqa: F401  (fixture)


@pytest.fixture
def page(application, scans):  # noqa: F811
    log_in("ada", scans["ada"])
    workspace = Workspace()
    workspace.show()
    yield workspace.patients_page
    workspace.close()


def viewer(page, patient_id, position=0):
    patient = get_patient(patient_id)
    dialog = ScanDialog(page, patient, load_scan(list_scans(patient_id)[position]["scan_id"], patient))
    dialog.show()
    QApplication.processEvents()
    return dialog


def picture(dialog):
    return dialog.view.grab().toImage()


def test_slices_and_windows(page):
    dialog = viewer(page, 4)
    assert not dialog.identity.isVisible() and dialog.view.isVisible()
    assert dialog.position.text() == "Slice 20 of 40, position -2 mm"
    first = picture(dialog)
    QApplication.sendEvent(dialog.slider, QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier))
    assert dialog.position.text() == "Slice 21 of 40, position 2 mm"
    dialog.view.wheel_moved.emit(-1)
    assert picture(dialog) == first
    dialog.window.control.select_value("Bone")
    assert picture(dialog) != first
    dialog.close()


def test_scan_of_another_patient_is_hidden_first(page):
    dialog = viewer(page, 2)
    assert "patient ID 1, but the open patient has ID 2" in dialog.identity.text()
    assert not dialog.view.isVisible()
    dialog.show_button.click()
    assert dialog.view.isVisible() and dialog.identity.isVisible()  # the warning stays
    dialog.close()


def test_scans_tab_opens_the_viewer(page, monkeypatch):
    opened = []
    monkeypatch.setattr(patients_page.ScanDialog, "exec", lambda self: opened.append(self.scan))
    for row in range(page.list.count()):
        if page.list.item(row).data(Qt.ItemDataRole.UserRole) == 4:
            page.list.setCurrentRow(row)
    page.tabs.setCurrentWidget(page.scans_tab)
    QApplication.processEvents()
    buttons = [b for b in page.scans_tab.findChildren(QPushButton) if b.isVisible()]
    assert [b.accessibleName() for b in buttons] == ["Open CT head (phantom) of 14 Dec 2026"]
    buttons[0].click()
    assert opened[0]["folder"] == "demo-head"


def test_a_damaged_scan_is_explained(page, temporary_data_folder):
    page.list.setCurrentRow(1)
    scan = list_scans(4)[0]
    for path in (temporary_data_folder / "scans" / "demo-head").glob("*.dcm"):
        path.unlink()
    page.open_scan(scan)
    assert "files of this scan are missing" in page.message.text()


def test_reception_has_no_scans_tab(application, scans):  # noqa: F811
    log_in("reception", scans["reception"])
    workspace = Workspace()
    titles = [workspace.patients_page.tabs.tabText(i)
              for i in range(workspace.patients_page.tabs.count())]
    assert not any("Scans" in title or "notes" in title for title in titles)
    workspace.close()
