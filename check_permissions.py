"""Prove the permission gate actually holds. Run: python check_permissions.py"""

import time

from chopper import permissions as perm
from chopper.permissions import ActionRequest, Approval, InvalidRequest, NotApproved

perm.init_audit()


def attempt(label, request, approval=None, now=None):
    try:
        result = perm.run(request, approval=approval, now=now)
        print(f"RAN      {label}: {result}")
    except InvalidRequest as exc:
        print(f"REJECTED {label}: {exc}")
    except NotApproved as exc:
        print(f"BLOCKED  {label}: {exc}")


delete = ActionRequest("delete_file", {"path": "/Users/you/notes.txt"})
good = Approval(delete.fingerprint(), time.time())

print("\n1. Approved, in time")
attempt("delete notes.txt", delete, good)

print("\n2. Same approval, 61 seconds later")
attempt("delete notes.txt", delete, good, now=time.time() + 61)

print("\n3. Approval for notes.txt, request changed to notes2.txt")
sneaky = ActionRequest("delete_file", {"path": "/Users/you/notes2.txt"})
attempt("delete notes2.txt", sneaky, good)

print("\n4. No approval at all")
attempt("delete notes.txt", delete)

print("\n5. A tool that does not exist")
attempt("run_shell", ActionRequest("run_shell", {"cmd": "rm -rf /"}),
        Approval("whatever", time.time()))

print("\n6. Real tool, argument out of range")
attempt("volume 900", ActionRequest("set_volume", {"level": 900}))

print("\n7. Real tool, wrong type")
attempt("volume 'loud'", ActionRequest("set_volume", {"level": "loud"}))

print("\n8. Real tool, extra smuggled argument")
attempt("volume + extra", ActionRequest("set_volume",
                                        {"level": 30, "sudo": True}))

print("\n9. App not on the allowlist")
attempt("open Keychain", ActionRequest("open_app", {"name": "Keychain Access"}))

print("\n10. Low risk, allowlisted app, no approval needed by default?")
attempt("open Notes", ActionRequest("open_app", {"name": "Notes"}))

print("\n11. Model sent the number as a string (normalised first)")
attempt("volume '30'",
        perm.normalise(ActionRequest("set_volume", {"level": "30"})))

print("\n12. Wrong capitalisation on an allowlisted app")
attempt("open notes",
        perm.normalise(ActionRequest("open_app", {"name": "notes"})))

print("\n13. Still nonsense after normalising")
attempt("volume 'loud'",
        perm.normalise(ActionRequest("set_volume", {"level": "loud"})))

print("\n--- audit log ---")
for row in perm.recent_audit(12):
    print(f"{row['outcome']:9} {row['tool']:12} {row['detail'][:60]}")
