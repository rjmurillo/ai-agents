# Extension points

## Extension Points

- **Other forges.** Step 7 branches on `host`: `new_pr.py` for GitHub, `az repos pr create`
  for Azure DevOps. A further forge adds its own branch to Host Detection and step 7;
  the template-adaptation rules in step 3 are forge-independent.
- **Template changes.** Step 4's section list follows the repository PR
  template read in step 3. When that template gains a parsed section, add it to
  step 4 and to the Verification list together.
- **Branch naming.** Step 1's conventional-type mapping is the repository
  convention; a project with a different scheme changes that sub-step alone.
