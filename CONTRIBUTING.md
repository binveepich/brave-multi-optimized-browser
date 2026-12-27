# Contributing

1. Open an issue with three parts: description, expected result, how to check.
2. Create a `fix/...` or `feat/...` branch. Do not push directly to the main branch.
3. Run `python -m unittest`. If you change how Brave or extensions are opened, also run `python tests/check_brave.py`. If you change the interface, also run `python tests/check_ui.py`.
4. Write texts for users in English and add the Vietnamese translation to `brave_multi/ui/vi.json`.
5. Make sure the change contains no tokens, passwords, emails, internal IP addresses or profile data.
6. Use Conventional Commits and open a pull request with `Closes #<issue number>`.
