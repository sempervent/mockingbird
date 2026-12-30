# Installation

## Native path, preferred

Native deployment is preferred on the Raspberry Pi because ALSA device access is
more reliable without a container runtime.

Do not install Hailo dependencies on Mockingbird.

The commands below prepare a native installation. They do not start a
persistent service until the operator enables it after hardware commissioning.

### Packages

```bash
sudo apt-get install -y alsa-utils espeak-ng ffmpeg
```

### Service identity

```bash
sudo groupadd --system mockingbird
sudo useradd --system --gid mockingbird --groups audio \
  --home-dir /opt/mockingbird --shell /usr/sbin/nologin mockingbird
```

The service account needs membership in the `audio` group.

### Directories and permissions

```bash
sudo mkdir -p /opt/mockingbird /etc/mockingbird /var/lib/mockingbird
sudo chown mockingbird:mockingbird /opt/mockingbird /var/lib/mockingbird
sudo chown root:mockingbird /etc/mockingbird
sudo chmod 0755 /opt/mockingbird
sudo chmod 0750 /etc/mockingbird /var/lib/mockingbird
```

Working directory for the service is `/opt/mockingbird`.
Runtime state belongs in `/var/lib/mockingbird`.
Persistent configuration belongs in `/etc/mockingbird/mockingbird.toml`.

### Application files

Copy or clone the repository into `/opt/mockingbird`, then install locked
dependencies as the service account or an operator who can write that tree:

```bash
cd /opt/mockingbird
uv sync --locked
```

The systemd unit starts:

```text
/opt/mockingbird/.venv/bin/mockingbird serve
```

### Configuration

```bash
sudo cp config/mockingbird.example.toml /etc/mockingbird/mockingbird.toml
sudo chown root:mockingbird /etc/mockingbird/mockingbird.toml
sudo chmod 0640 /etc/mockingbird/mockingbird.toml
```

Edit the installed file for local devices and providers. Keep bind address
`127.0.0.1` unless LAN exposure and tokens are explicitly configured.
AUDITUS is not assumed to exist.

Confirm the tree before enabling a service:

```bash
uv run mockingbird --config config/mockingbird.mock.toml doctor
```

### systemd unit

```bash
sudo cp deploy/systemd/mockingbird.service /etc/systemd/system/
sudo systemctl daemon-reload
```

Enable the unit only after hardware commissioning:

```bash
sudo systemctl enable --now mockingbird.service
```

The unit sets `User=mockingbird`, `WorkingDirectory=/opt/mockingbird`,
`Environment=MOCKINGBIRD_CONFIG=/etc/mockingbird/mockingbird.toml`, and
`ReadWritePaths=/var/lib/mockingbird`.

## Container path

Container deployment improves reproducibility. It is not the default for the
first Pi installation.

```bash
docker compose config
docker buildx bake --print
docker compose up --build
```

The Compose file mounts ALSA devices explicitly. Privileged mode is not the
default. Published ports bind to `127.0.0.1`. Inside the container the process
binds `0.0.0.0` and sets `lan_exposure` so the non-localhost bind is explicit.
Supply `MOCKINGBIRD_SERVER__ADMIN_TOKEN` and `MOCKINGBIRD_SERVER__READ_TOKEN`
from the operator environment. Do not commit token values.

Docker and Podman were unavailable during CONSERVATIO. These commands remain
the documented validation path.

## Kiosk

A dedicated display can run Chromium in kiosk mode against
`http://127.0.0.1:8080`. A full desktop environment is not required. See
`deploy/kiosk/`.

The kiosk unit requires `mockingbird.service` and
`/usr/bin/chromium`.

## Ansible

Provisioning is idempotent and must be invoked with an explicit inventory and
limit:

```bash
ansible-playbook -i deploy/ansible/inventory.example.ini \
  deploy/ansible/mockingbird.yml --limit mockingbird --check
```

Do not deploy to production hardware automatically.
The playbook creates the service group, service account, directories,
configuration file if absent, and systemd unit. It does not start the service.
