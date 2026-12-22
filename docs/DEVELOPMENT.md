# Development

[Back to the README](../README.md)

## Local setup

Follow the README’s virtual-environment setup and run database migrations before starting Django. `core.settings` uses SQLite and enables debug mode for local work. Production uses a separate settings module.

The local environment file is ignored by Git. Django does not automatically read it: environment variables must be exported by your shell or provided by a process manager. Never paste production values into tracked settings or documentation.

## Bundled learning content

From `core/`, populate a local development database with the same import commands used by the build:

```bash
python manage.py import_bilets
python manage.py sync_bilet_image_repairs
python manage.py import_road_signs --official
python manage.py import_materials
python manage.py build_similar_groups
```

Use a local database. Review command behavior before invoking imports against production, especially flags that force replacement of existing content. School-created student accounts and administrator-edited content are managed through the application.

## Checks

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test avto --noinput
```

For a focused security regression run:

```bash
python manage.py test avto.test_security avto.test_teacher_access avto.test_lockout avto.test_devices avto.test_reset_csrf --noinput
```

Test changed workflows in a browser as well: mobile and desktop, light and dark themes, and the appropriate student/teacher role. Use synthetic accounts and keep screenshots free of private student information.

## Frontend conventions

Django renders the application templates. Most interaction is plain JavaScript and CSS; the main application does not require a frontend build to run. The `frontend/` directory contains supporting visual tools with their own instructions.

- Public website: `core/templates/site/` and `core/static/site/`.
- Student panel: `core/templates/dashboard/` and `core/static/dashboard/`.
- Shared exam interface: `core/templates/exam/` and `core/static/exam/`.
- Static URLs are versioned by file modification time to refresh browser caches after deployment.
- Keep page styles outside vendor/theme directories. Preserve keyboard access and reduced-motion behavior.

## Translations

Uzbek Latin is the source interface language. Russian and Uzbek Cyrillic translations are in `core/locale/`.

```bash
python manage.py makemessages -l ru -l uz_KR
python manage.py compilemessages
```

These commands require GNU gettext. Review generated catalogs before committing; do not overwrite unrelated translation work.

## Changes and reviews

Keep changes focused. Explain the user-visible behavior, include meaningful validation, and add migrations when models change. Do not commit credentials, databases, generated backups, private uploads or unrelated workspace changes. Preserve existing teacher permissions, session ownership checks and CSRF protection.

See the [engineering reference](ENGINEERING.md) for application-specific details.
