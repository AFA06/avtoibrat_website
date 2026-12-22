# Security policy

## Report privately

Please do not publish credentials, student records, or a vulnerability’s reproduction details in a public issue.

Contact the repository owner privately through an established school contact. If GitHub private vulnerability reporting is enabled, use the repository’s **Security → Report a vulnerability** option. Share the affected page or component, expected versus observed behavior, and a minimal reproduction using synthetic data.

Do not test against real student accounts, alter production data, or disrupt the service. Coordinate any production security testing with the owner first.

## Credentials and personal data

- Never commit `.env` files, tokens, passwords, private SSH keys, database exports or backups.
- Production secrets belong in protected server configuration or repository Actions secrets where required.
- If a credential is published, revoke or rotate it. Deleting it from the latest commit does not remove older copies.
- Check screenshots and logs for student information before attaching them to an issue.

## Maintenance

Dependency pins in `requirements.txt` are reproducible versions, not a guarantee that all current security patches are installed. Review upstream security releases, validate updates in an isolated environment, and prepare backups and recovery before production changes.

See [production operations](docs/OPERATIONS.md) for deployment and recovery procedures.
