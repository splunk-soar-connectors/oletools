# Breaking Changes

* On SOAR installations that select Python 3.13, Unicode matching can change the OleID VBA indicator and the MacroRaptor `autoexec`, `write`, `suspicious`, and match outputs from `run mraptor scan`. Revalidate playbook conditions that use these outputs before upgrading.

# Features

* Added support for Python 3.13 on SOAR installations that enable it.

# Bug Fixes
