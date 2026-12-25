#!/usr/bin/env bash
# Deploy the committed HEAD to the production server: ./deploy/deploy.sh
# Uploads a new release, builds it (pip, collectstatic, migrate, bundled imports), switches the
# `current` link and reloads gunicorn. Keeps the last 3 releases; roll back by pointing `current`
# at an older one and running `systemctl reload avtoibrat`.
set -euo pipefail
SERVER="${AVTO_SERVER:-avtoadmin@189.74.96.215}"
KEY="${AVTO_SSH_KEY:-$HOME/.ssh/id_ed25519}"
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
    echo "Uncommitted changes: only the committed HEAD is deployed." >&2
fi
REL="$(date +%Y%m%d-%H%M%S)-$(git rev-parse --short HEAD)"
echo "Uploading release $REL"
git archive --format=tar HEAD | ssh -i "$KEY" "$SERVER" "sudo -n mkdir -p /srv/avtoibrat/releases/$REL && sudo -n tar -x -C /srv/avtoibrat/releases/$REL"

ssh -i "$KEY" "$SERVER" sudo -n env REL="$REL" bash -s <<'REMOTE'
set -euo pipefail
cd /srv/avtoibrat
chown -R avtoibrat:avtoibrat "releases/$REL"
[[ -d venv ]] || sudo -u avtoibrat python3 -m venv venv
sudo -u avtoibrat bash -c "set -a; source /srv/avtoibrat/.env; set +a; source /srv/avtoibrat/venv/bin/activate; cd /srv/avtoibrat/releases/$REL/core && ./build.sh" 2>&1 | grep -v "^Requirement already satisfied" | tail -25
cp "releases/$REL/deploy/avtoibrat.service" /etc/systemd/system/avtoibrat.service
cp "releases/$REL/deploy/avtoibrat-consult.service" /etc/systemd/system/avtoibrat-consult.service
cp "releases/$REL/deploy/avtoibrat-consult.timer" /etc/systemd/system/avtoibrat-consult.timer
systemctl daemon-reload
ln -sfn "/srv/avtoibrat/releases/$REL" current.new && mv -T current.new current
if systemctl is-active --quiet avtoibrat; then systemctl restart avtoibrat; else systemctl enable --now avtoibrat; fi
systemctl enable --now avtoibrat-consult.timer
ls -1dt releases/*/ | tail -n +4 | xargs -r rm -rf
sleep 2
systemctl is-active avtoibrat
REMOTE
echo "Deployed $REL"
