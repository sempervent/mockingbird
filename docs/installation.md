# Installation

## Native path, preferred

Native deployment is preferred on the Raspberry Pi because ALSA device access is
more reliable without a container runtime.

```bash
sudo apt-get install -y alsa-utils espeak-ng ffmpeg
uv sync --locked
uv run mockingbird --config config/mockingbird.mock.toml doctor
```

Do not install Hailo dependencies on Mockingbird.

Persistent configuration belongs in `/etc/mockingbird/mockingbird.toml`.
Runtime state belongs in `/var/lib/mockingbird`.

```bash
sudo cp deploy/systemd/mockingbird.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now mockingbird.service
```

The service account needs membership in the `audio` group.

## Container path

Container deployment improves reproducibility. It is not the default for the
first Pi installation.

```bash
docker compose config
docker buildx bake --print
docker compose up --build
```

The Compose file mounts ALSA devices explicitly. Privileged mode is not the
default.

## Kiosk

A dedicated display can run Chromium in kiosk mode against
`http://127.0.0.1:8080`. A full desktop environment is not required. See
`deploy/kiosk/`.

## Ansible

Provisioning is idempotent and must be invoked with an explicit inventory and
limit:

```bash
ansible-playbook -i deploy/ansible/inventory.example.ini \
  deploy/ansible/mockingbird.yml --limit mockingbird --check
```

Do not deploy to production hardware automatically.
