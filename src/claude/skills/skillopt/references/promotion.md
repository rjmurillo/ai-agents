# Promotion

1. Confirm the canonical source still hashes to the evaluated incumbent.
2. Apply the accepted candidate to the canonical source, not to an eval copy
   or a generated mirror.
3. Hash the canonical source after applying it
   (`skillopt.py hash canonical.md --expect <candidate sha256>`). It must
   equal the accepted candidate's hash before you check the live copy.
4. Regenerate mirrors, run the owner's tests, and load the skill once.
5. Commit and push through the owner's repository workflow.
6. Reload the live skill and confirm its hash matches the canonical file.

If any step stops short, report `ACCEPTED_NOT_DEPLOYED`. Never call an
eval-workspace candidate installed.
