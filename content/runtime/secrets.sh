# Runtime credentials are local to this installation and survive container recreation.
secret() (
    set -eu
    umask 077
    dir=/lzcapp/var/private
    mkdir -p "$dir"
    name=$1
    target="$dir/$name"
    if [ ! -f "$target" ]; then
        temp=$(mktemp "$dir/.$name.XXXXXX")
        trap 'rm -f "$temp"' EXIT
        value=$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')
        [ "${#value}" = 48 ]
        printf '%s\n' "$value" > "$temp"
        # Concurrent starts may race. Publish exactly one complete file.
        ln "$temp" "$target" 2>/dev/null || [ -f "$target" ]
    fi
    value=$(cat "$target")
    case "$value" in ''|*[!0-9a-f]*) echo "Invalid private credential: $name" >&2; exit 1;; esac
    [ "${#value}" = 48 ] || { echo "Invalid private credential length: $name" >&2; exit 1; }
    printf '%s' "$value"
)
