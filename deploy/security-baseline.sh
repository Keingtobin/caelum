#!/usr/bin/env bash
set -uo pipefail

section() {
    printf '\n=== %s ===\n' "$1"
}

run() {
    printf '\n$ %s\n' "$*"
    "$@" 2>&1 || printf '(exit code %s)\n' "$?"
}

check_system() {
    section "1. System and updates"
    run date
    run uname -r
    run grep PRETTY_NAME /etc/os-release
    run uptime -p
    run ls /var/run/reboot-required
    run apt list --upgradable
    run systemctl is-enabled unattended-upgrades
    run apt-config dump APT::Periodic
}

check_accounts() {
    section "2. Accounts"
    run id
    run grep -E '/(bash|sh|zsh|fish)$' /etc/passwd
    run getent group sudo docker lxd
    run snap list lxd
    run sudo -l -U "$(id -un)"
}

check_network() {
    section "3. Network and firewall"
    run ip -brief address
    run ip route show default
    run sudo ss -tulpn
    run sudo ufw status verbose
    run sudo iptables -S INPUT
    run sudo iptables -S DOCKER-USER
    run sudo ip6tables -S INPUT
    run sudo ip6tables -S DOCKER-USER
}

check_ssh() {
    section "4. SSH"
    printf '\n$ sudo sshd -T (selected settings)\n'
    sudo sshd -T 2>&1 | grep -Ei '^(port|listenaddress|permitrootlogin|passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication|allowusers|allowgroups|x11forwarding|maxauthtries) |error|not found'
    run ssh-keygen -lf "$HOME/.ssh/authorized_keys"
}

check_files() {
    section "5. File permissions"
    run stat -c '%A %U:%G %n' \
        "$HOME" \
        "$HOME/.ssh" \
        "$HOME/.ssh/authorized_keys" \
        "$HOME/.ssh/caelum_deploy" \
        "$HOME/caelum" \
        "$HOME/caelum/.env" \
        "$HOME/caelum/deploy/deploy.sh" \
        "$HOME/.config/systemd/user/caelum-sync.service" \
        /var/run/docker.sock
}

check_docker() {
    section "6. Docker"
    run docker version --format 'client {{.Client.Version}}, server {{.Server.Version}}'
    run docker info --format '{{range .SecurityOptions}}{{println .}}{{end}}'
    run docker ps --all --format '{{.Names}} | {{.Image}} | {{.Status}} | {{.Ports}}'
    run docker network ls

    local container
    for container in $(docker ps --quiet 2>/dev/null); do
        docker inspect "$container" --format '{{.Name}}
  user:          {{or .Config.User "image default"}}
  privileged:    {{.HostConfig.Privileged}}
  read-only:     {{.HostConfig.ReadonlyRootfs}}
  cap_drop:      {{.HostConfig.CapDrop}}
  security_opt:  {{.HostConfig.SecurityOpt}}
  memory limit:  {{.HostConfig.Memory}}
  pids limit:    {{.HostConfig.PidsLimit}}
  networks:      {{range $name, $_ := .NetworkSettings.Networks}}{{$name}} {{end}}
  mounts:        {{range .Mounts}}{{.Source}} -> {{.Destination}} (writable: {{.RW}}) {{end}}'
    done
}

probe() {
    local container="$1" label="$2" host="$3" port="$4" image
    image="$(docker inspect caelum-web --format '{{.Config.Image}}')"
    if docker run --rm --network "container:$container" --entrypoint timeout "$image" \
        3 nc -z "$host" "$port" >/dev/null 2>&1; then
        printf 'CONNECTED     %s (%s:%s)\n' "$label" "$host" "$port"
    else
        printf 'no connection %s (%s:%s)\n' "$label" "$host" "$port"
    fi
}

check_container_reach() {
    local container="$1" expected="$2"
    section "7. What $container can connect to"
    printf "Should connect only to: %s\n" "$expected"
    if ! docker inspect "$container" >/dev/null 2>&1; then
        printf 'Skipped: %s does not exist\n' "$container"
        return
    fi

    local router server web database home_address
    home_address="$(curl -4 --silent --max-time 10 https://one.one.one.one/cdn-cgi/trace | sed -n "s/^ip=//p")"
    router="$(ip route show default | awk '{print $3; exit}')"
    server="$(ip route get 1.1.1.1 | awk '{for (i = 1; i < NF; i++) if ($i == "src") print $(i + 1)}')"
    web="$(docker inspect caelum-web --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}')"
    database="$(docker inspect caelum-db --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}')"

    probe "$container" "web" "$web" 80
    probe "$container" "database" "$database" 5432
    probe "$container" "router DNS" "$router" 53
    probe "$container" "router admin page" "$router" 80
    probe "$container" "router admin page (HTTPS)" "$router" 443
    probe "$container" "server SSH" "$server" 22
    if [[ -n "$home_address" ]]; then
        probe "$container" "home public address" "$home_address" 80
        probe "$container" "home public address (HTTPS)" "$home_address" 443
    else
        printf "NOT TESTED    home public address (could not look it up)\n"
    fi
    probe "$container" "internet" 1.1.1.1 443
    probe "$container" "internet by name" one.one.one.one 443
}

main() {
    check_system
    check_accounts
    check_network
    check_ssh
    check_files
    check_docker
    check_container_reach caelum-web "web"
    check_container_reach caelum-tunnel "web, internet"
    check_container_reach caelum-api "web, database"
    check_container_reach caelum-poller "database, internet"
}

main "$@"
