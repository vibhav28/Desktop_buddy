"""Regression checks for everything that can be tested without a GUI.

Run:  python check_all.py

No window opens, no model is called, nothing is written to your real
database except the audit rows the permission tests create. If this
passes, the logic underneath Chopper is sound; if it fails, fix that
before looking at the UI.
"""

import time

from PySide6.QtCore import QRect

from chopper import appearance, permissions as perm, tools
from chopper.peek import trigger_rect
from chopper.permissions import ActionRequest, Approval, InvalidRequest, NotApproved

passed = failed = 0


def check(label, got, want):
    global passed, failed
    if got == want:
        passed += 1
        print(f"  pass  {label}")
    else:
        failed += 1
        print(f"  FAIL  {label}\n          wanted {want!r}\n          got    {got!r}")


print("\nappearance: day/night boundaries")
for hour, want in [(0, "night"), (6, "night"), (7, "day"), (12, "day"),
                   (18, "day"), (19, "night"), (23, "night")]:
    check(f"hour {hour}", appearance.appearance_for_hour(hour), want)
check("manual Day beats the clock",
      appearance.resolve_appearance("day"), "day")
check("manual Night beats the clock",
      appearance.resolve_appearance("night"), "night")

print("\npeek: trigger zone geometry")
screen = QRect(0, 25, 1728, 1092)
mid = trigger_rect(QRect(433, 806, 200, 230), screen)
check("mid-screen zone does not touch the left edge", mid.left() > 0, True)
check("mid-screen zone sits on the parked spot", mid.contains(QRect(433, 806, 200, 230)), True)
edge = trigger_rect(QRect(8, 400, 200, 230), screen)
check("near-edge zone reaches the screen edge", edge.left(), 0)
check("zone never escapes the screen", screen.contains(edge), True)

print("\ntools: argument coercion")
level = tools.Param("level", int, minimum=0, maximum=100)
app = tools.Param("name", str, choices=("Safari", "Notes"))
check("'30' becomes 30", level.coerce("30"), 30)
check("'30.5' is left alone", level.coerce("30.5"), "30.5")
check("'loud' is left alone", level.coerce("loud"), "loud")
check("True is left alone", level.coerce(True), True)
check("'notes' becomes 'Notes'", app.coerce("notes"), "Notes")
check("unknown app left alone", app.coerce("Keychain"), "Keychain")

print("\npermissions: the gate")
perm.init_audit()
delete = ActionRequest("delete_file", {"path": "/tmp/x.txt"})
ok = Approval(delete.fingerprint(), time.time())


def outcome(request, approval=None, now=None):
    try:
        perm.run(request, approval=approval, now=now)
        return "ran"
    except InvalidRequest:
        return "rejected"
    except NotApproved:
        return "blocked"


check("approved and fresh", outcome(delete, ok), "ran")
check("approval expired", outcome(delete, ok, now=time.time() + 61), "blocked")
check("argument changed after approval",
      outcome(ActionRequest("delete_file", {"path": "/tmp/y.txt"}), ok), "blocked")
check("no approval", outcome(delete), "blocked")
check("tool not in the registry",
      outcome(ActionRequest("run_shell", {"cmd": "rm -rf /"}),
              Approval("anything", time.time())), "rejected")
check("argument out of range",
      outcome(ActionRequest("set_volume", {"level": 900})), "rejected")
check("smuggled extra argument",
      outcome(ActionRequest("set_volume", {"level": 30, "sudo": True})), "rejected")
check("app not on the allowlist",
      outcome(ActionRequest("open_app", {"name": "Keychain Access"})), "rejected")
check("low risk still asks by default",
      outcome(perm.normalise(ActionRequest("open_app", {"name": "Notes"}))), "blocked")
check("string number normalised then run",
      outcome(perm.normalise(ActionRequest("set_volume", {"level": "50"})),
              Approval(perm.normalise(ActionRequest("set_volume",
                                                    {"level": "50"})).fingerprint(),
                       time.time())), "ran")

print(f"\n{passed} passed, {failed} failed")
raise SystemExit(1 if failed else 0)
