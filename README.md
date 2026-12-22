<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="core/static/brand/logo-white.png">
    <img src="core/static/brand/logo.png" alt="AvtoIbrat" width="300">
  </picture>

  <h1>Driving school. Connected learning.</h1>
  <p>The AvtoIbrat website, student practice platform, and school management system.</p>

  <p>
    <a href="https://avtoibrat.uz">Visit the website</a> ·
    <a href="#platform">Explore the platform</a> ·
    <a href="#getting-started">Run locally</a> ·
    <a href="docs/OPERATIONS.md">Deployment guide</a>
  </p>

  <img alt="Django 6.0" src="https://img.shields.io/badge/Django-6.0-0C4B33?logo=django&logoColor=white">
  <img alt="Python 3.12 or newer" src="https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white">
  <img alt="PostgreSQL in production" src="https://img.shields.io/badge/PostgreSQL-Production-4169E1?logo=postgresql&logoColor=white">
  <img alt="Three interface languages" src="https://img.shields.io/badge/Languages-UZ%20%C2%B7%20UZ--Cyrl%20%C2%B7%20RU-16856B">
</div>

<br>

![AvtoIbrat production website on desktop](docs/images/home-desktop.png)

## Platform

One system for discovering the school, preparing for an exam, and following student progress.

| For visitors | For students | For the school |
| --- | --- | --- |
| Courses and enrollment requests | Bilet and topic practice | Students, teachers and groups |
| School information and achievements | Similar-question and numeric practice | Assignments and completion tracking |
| Public course and contact pages | Marathon and real-exam modes | Student activity and attempt history |
| Mobile-friendly browsing | Lecture notes, road signs and bookmarks | Question, lesson and website content management |

**Progress with context.** Topic mastery shows overall learning, while a separate topic-mode indicator shows which questions were answered through that specific topic test. Teachers can distinguish this work from bilet practice.

**Designed for phones and desktops.** Light and dark themes, touch navigation, and home-screen web shortcuts support classroom and independent study. Student accounts are created by the school; there is no public student registration.

<details>
  <summary><strong>See the mobile experience</strong></summary>
  <br>
  <img src="docs/images/home-mobile.png" alt="Public AvtoIbrat homepage on a mobile screen" width="320">
</details>

*Screenshots show the public production homepage, captured December 2026. No signed-in student records are included.*

## Getting started

Use **Python 3.12 or newer**. Install FFmpeg if you will process audio uploads. SQLite is used for local development; production uses PostgreSQL.

```bash
git clone https://github.com/AFA06/avtoibrat_website.git
cd avtoibrat_website
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
cd core
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open **[the website](http://127.0.0.1:8000/uz/)** or **[the admin panel](http://127.0.0.1:8000/admin/)**. To populate the bundled practice content, follow the [development guide](docs/DEVELOPMENT.md).

> Local settings are for development only. Production must use `core.settings_prod`, private environment configuration, and HTTPS. A root `.env` file is ignored by Git but is not loaded automatically by Django.

## Project map

```text
core/
├── avto/          Application logic, models, management commands and tests
├── core/          Django settings, routes and WSGI entry point
├── templates/     Public site, student panel and school administration
├── static/        Styles, scripts, branding and bundled learning assets
└── locale/        Interface translations
deploy/            Deployment script and service/proxy configuration
docs/              Setup, operations and engineering notes
frontend/          Supporting visual-development tools and prototypes
```

## Development and operations

| Guide | What it covers |
| --- | --- |
| [Development](docs/DEVELOPMENT.md) | Content imports, tests, translations and contribution conventions |
| [Operations](docs/OPERATIONS.md) | Production configuration, SSH access, deployments, backups and recovery |
| [Engineering reference](docs/ENGINEERING.md) | Exam behavior, question placement, content storage and monitoring |
| [Security policy](SECURITY.md) | Private reporting and handling credentials or student data |

Run the application checks from `core/`:

```bash
python manage.py check
python manage.py test avto --noinput
```

Production is deployed explicitly through `bash deploy/deploy.sh`; pushing a commit alone does not deploy the website. See the [production checklist](docs/OPERATIONS.md#deployment).

## Security and data

- Keep environment files, database exports, private uploads and credentials outside Git.
- Use a separate administrator account with SSH keys and `sudo` for server administration.
- Treat backups as sensitive: they contain school records and student information.
- Report suspected vulnerabilities privately using [the security policy](SECURITY.md).

Repository visibility does not establish an open-source license. No project-wide open-source license is declared here; check ownership and third-party terms before reusing code, branding or learning materials.
