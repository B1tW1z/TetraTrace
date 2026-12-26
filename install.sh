#!/usr/bin/env bash
# TetraTrace — b1tw1z:3
# TetraTrace installer for Linux and macOS.
#
# Checks what TetraTrace needs and, for anything missing, asks before installing it:
#   - a container engine: Docker with Compose v2, or Podman with podman-compose
#   - curl (start.sh uses it to wait for the server)
#   - bash 4+ and the usual coreutils (present on every supported system)
#
# Usage: ./install.sh          Ask before each install.
#        ./install.sh --yes    Install everything missing without asking.
#        ./install.sh --check  Only report; install nothing. Exit code 1 if something is missing.
#
# Afterwards run ./start.sh (or start.bat on Windows).
set -euo pipefail
cd "$(dirname "$0")"

assume_yes=false
check_only=false
for arg in "$@"; do
  case "$arg" in
    -y|--yes) assume_yes=true ;;
    --check) check_only=true ;;
    -h|--help) sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $arg (see --help)" >&2; exit 2 ;;
  esac
done

bold() { printf '\033[1m%s\033[0m\n' "$*"; }
ok() { printf '  \033[32mok\033[0m       %s\n' "$*"; }
missing() { printf '  \033[33mmissing\033[0m  %s\n' "$*"; }

ask() {  # ask "Question?" -> 0 for yes
  $assume_yes && return 0
  local answer
  read -r -p "$1 [y/N] " answer </dev/tty || return 1
  [[ "$answer" =~ ^[Yy]([Ee][Ss])?$ ]]
}

sudo_cmd() {
  if [[ $EUID -eq 0 ]]; then "$@"; elif command -v sudo >/dev/null; then sudo "$@"; else
    echo "Need root to run: $*" >&2; return 1; fi
}

# --- What is installed? -----------------------------------------------------------
have_docker_compose() { command -v docker >/dev/null && docker compose version >/dev/null 2>&1; }
have_podman_compose() { command -v podman >/dev/null && command -v podman-compose >/dev/null; }
have_engine() { have_docker_compose || have_podman_compose; }

os="$(uname -s)"
pkg=""
if [[ "$os" == "Darwin" ]]; then
  command -v brew >/dev/null && pkg=brew
elif [[ -f /etc/NIXOS ]]; then
  pkg=nixos
else
  for candidate in apt-get dnf zypper pacman apk; do
    command -v "$candidate" >/dev/null && { pkg=$candidate; break; }
  done
fi

install_packages() {  # install_packages <packages for this package manager...>
  case "$pkg" in
    apt-get) sudo_cmd apt-get update && sudo_cmd apt-get install -y "$@" ;;
    dnf) sudo_cmd dnf install -y "$@" ;;
    zypper) sudo_cmd zypper --non-interactive install "$@" ;;
    pacman) sudo_cmd pacman -S --needed --noconfirm "$@" ;;
    apk) sudo_cmd apk add "$@" ;;
    brew) brew install "$@" ;;
    *) return 1 ;;
  esac
}

bold "TetraTrace dependency check ($os${pkg:+, $pkg})"
problems=0

# --- Container engine ---------------------------------------------------------------
if have_docker_compose; then
  ok "Docker $(docker version --format '{{.Server.Version}}' 2>/dev/null || echo '') with Compose v2"
elif have_podman_compose; then
  ok "Podman $(podman --version | awk '{print $3}') with podman-compose"
else
  missing "container engine (Docker + Compose v2, or Podman + podman-compose)"
  problems=$((problems + 1))
  if ! $check_only; then
    case "$pkg" in
      apt-get)
        if ask "Install Docker (docker.io + docker-compose-v2) with apt?"; then
          install_packages docker.io docker-compose-v2 || install_packages docker.io docker-compose-plugin
          sudo_cmd systemctl enable --now docker || true
          if ask "Add $USER to the docker group so Docker works without sudo (log out and in afterwards)?"; then
            sudo_cmd usermod -aG docker "$USER"
          fi
        fi ;;
      dnf|zypper)
        if ask "Install Podman and podman-compose with $pkg?"; then
          install_packages podman podman-compose
        fi ;;
      pacman)
        if ask "Install Docker and docker-compose with pacman?"; then
          install_packages docker docker-compose docker-buildx
          sudo_cmd systemctl enable --now docker || true
          if ask "Add $USER to the docker group (log out and in afterwards)?"; then
            sudo_cmd usermod -aG docker "$USER"
          fi
        fi ;;
      apk)
        if ask "Install Docker and docker-cli-compose with apk?"; then
          install_packages docker docker-cli-compose
          sudo_cmd rc-update add docker default || true
          sudo_cmd service docker start || true
        fi ;;
      brew)
        if ask "Install Podman and podman-compose with Homebrew (and start a Podman VM)?"; then
          install_packages podman podman-compose
          podman machine init 2>/dev/null || true
          podman machine start || true
        else
          echo "  Or install Docker Desktop: https://www.docker.com/products/docker-desktop/"
        fi ;;
      nixos)
        echo "  On NixOS, enable a container engine in configuration.nix and rebuild:"
        echo "    virtualisation.docker.enable = true;   # or: virtualisation.podman.enable = true;"
        echo "    environment.systemPackages = [ pkgs.docker-compose ];   # or pkgs.podman-compose"
        echo "  To try TetraTrace without changing the system:"
        echo "    nix-shell -p podman podman-compose --run ./start.sh"
        ;;
      *)
        echo "  Install Docker (https://docs.docker.com/engine/install/) or Podman, then re-run." ;;
    esac
  fi
fi

# --- curl ----------------------------------------------------------------------------
if command -v curl >/dev/null; then
  ok "curl"
else
  missing "curl"
  problems=$((problems + 1))
  if ! $check_only && [[ -n "$pkg" && "$pkg" != nixos ]] && ask "Install curl with $pkg?"; then
    install_packages curl
  fi
fi

# --- bash version (macOS ships bash 3.2; start.sh works with it, but say so) ----------
if (( BASH_VERSINFO[0] < 4 )); then
  echo "  note     bash ${BASH_VERSION} is old but supported. 'brew install bash' is optional."
fi

# --- Result -------------------------------------------------------------------------
echo
if have_engine && command -v curl >/dev/null; then
  bold "Everything TetraTrace needs is installed. Run ./start.sh"
  exit 0
fi
if $check_only; then
  echo "$problems missing. Run ./install.sh to install them."
else
  echo "Some dependencies are still missing (see above). Install them, then run ./start.sh"
fi
exit 1
