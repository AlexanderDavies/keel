#!/bin/sh
# keel:begin kafka-topics-lib
# Keel-owned: `keel upgrade` replaces this file. Declare topics in topics.sh, next to lib/.
#
#   sh lib/topics-lib.sh check <app_name>          list every problem in topics.sh and schemas/; exit 1 if any
#   sh lib/topics-lib.sh list                      <name> <partitions> <retention.ms> <cleanup> <value file or ->
#   sh lib/topics-lib.sh apply <bootstrap>         create missing topics and set their configs; never deletes
#   sh lib/topics-lib.sh register <registry_url>   register each value schema once the registry finds it compatible
#   sh lib/topics-lib.sh history-check <registry_url> <base_ref>
#       CI only (git, curl): load each schema's versions at <base_ref> into an empty registry, then test the
#       working-tree schema against them with BACKWARD_TRANSITIVE
#
# POSIX sh: it runs in the broker image (BusyBox sh and wget, no curl) and in CI (bash, curl, git).

CONTENT_TYPE='application/vnd.schemaregistry.v1+json'
DLQ_RETENTION_MS=1209600000

cd "$(dirname "$0")/.." || exit 2

_topics=''      # one line per declared topic: name partitions retention.ms cleanup key value dlq ("-" when absent)
_names=' '      # declared topic names, space-separated
_values=' '     # value files used, space-separated
_problems=''
_failed=0

_usage() {
    echo "usage: sh lib/topics-lib.sh check <app_name> | list | apply <bootstrap> | register <registry_url>" \
        "| history-check <registry_url> <base_ref>" >&2
    exit 2
}

_problem() {
    _problems="$_problems$1
"
}

_is_count() {
    case $1 in ''|0*|*[!0-9]*) return 1 ;; esac
}

_retention_ms() {
    case $1 in
    -1) echo -1 ;;
    *d) _is_count "${1%d}" && echo $((${1%d} * 86400000)) ;;
    *h) _is_count "${1%h}" && echo $((${1%h} * 3600000)) ;;
    *) return 1 ;;
    esac
}

# topic <name> --partitions <n> --value <file.avsc> [--retention <N>d|<N>h|-1] [--cleanup delete|compact]
#       [--key <field>] [--no-dlq]
topic() {
    _t_name=${1:-}
    if [ $# -gt 0 ]; then shift; fi
    _t_parts=- _t_retention=7d _t_cleanup=delete _t_key=- _t_value=- _t_dlq=yes
    while [ $# -gt 0 ]; do
        case $1 in
        --no-dlq) _t_dlq=no; shift ;;
        --partitions|--retention|--cleanup|--key|--value)
            if [ $# -lt 2 ]; then
                _problem "topic $_t_name: $1 needs a value"
                break
            fi
            case $1 in
            --partitions) _t_parts=$2 ;;
            --retention) _t_retention=$2 ;;
            --cleanup) _t_cleanup=$2 ;;
            --key) _t_key=$2 ;;
            --value) _t_value=$2 ;;
            esac
            shift 2 ;;
        *) _problem "topic $_t_name: unknown option $1"; shift ;;
        esac
    done
    case $_t_name in
    ''|-*|*[!A-Za-z0-9._-]*) _problem "topic '$_t_name': not a topic name"; return 0 ;;
    esac
    case $_names in
    *" $_t_name "*) _problem "topic $_t_name is declared more than once"; return 0 ;;
    esac
    if [ "$_t_parts" = - ]; then
        _problem "topic $_t_name: --partitions is missing"
    elif ! _is_count "$_t_parts"; then
        _problem "topic $_t_name: --partitions must be a whole number above 0"; _t_parts=-
    fi
    if [ "$_t_value" = - ]; then
        _problem "topic $_t_name: --value is missing"
    else
        case $_t_value in
        *.avsc) case $_t_value in *[!A-Za-z0-9._-]*) _t_value=bad ;; esac ;;
        *) _t_value=bad ;;
        esac
        if [ "$_t_value" = bad ]; then
            _problem "topic $_t_name: --value must name an .avsc file in schemas/"; _t_value=-
        fi
    fi
    if ! _t_ms=$(_retention_ms "$_t_retention"); then
        _problem "topic $_t_name: --retention must be <N>d, <N>h or -1"; _t_ms=-
    fi
    case $_t_cleanup in
    delete) ;;
    compact) [ "$_t_key" != - ] || _problem "topic $_t_name: --cleanup compact needs --key" ;;
    *) _problem "topic $_t_name: --cleanup must be delete or compact"; _t_cleanup=- ;;
    esac
    case $_t_key in -) ;; *[!A-Za-z0-9_]*) _problem "topic $_t_name: --key must be a field name"; _t_key=- ;; esac
    _names="$_names$_t_name "
    _values="$_values$_t_value "
    _topics="$_topics$_t_name $_t_parts $_t_ms $_t_cleanup $_t_key $_t_value $_t_dlq
"
}

_load() {
    if [ ! -f topics.sh ]; then
        echo "topics-lib: no topics.sh in $(pwd)" >&2
        exit 1
    fi
    . ./topics.sh
}

# Stops before touching a broker or registry when a declaration is malformed.
_require_well_formed() {
    if [ -n "$_problems" ]; then
        printf '%s' "$_problems" >&2
        echo "topics.sh has problems; see: sh lib/topics-lib.sh check <app_name>" >&2
        exit 1
    fi
}

# _each <function>: calls it with the fields of each declared topic, in order.
_each() {
    _each_ifs=$IFS
    IFS='
'
    for _each_record in $_topics; do
        IFS=$_each_ifs
        "$1" $_each_record
    done
    IFS=$_each_ifs
}

# Prints the registry's `messages` from a verbose compatibility answer, one per line.
_print_messages() {
    _pm=$(printf '%s\n' "$1" | sed -n 's/.*"messages" *: *\[//p' | sed 's/\] *} *$//' |
        awk 'BEGIN { FS = "\",\"" } { for (i = 1; i <= NF; i++) { m = $i; sub(/^"/, "", m); sub(/"$/, "", m);
            gsub(/\\"/, "\"", m); if (m != "") print "  " m } }')
    if [ -n "$_pm" ]; then printf '%s\n' "$_pm"; else printf '  %s\n' "$1"; fi
}

# The registry request body for a schema on stdin: {"schema":"<the schema as one escaped JSON string>"}.
_schema_body() {
    printf '{"schema":"%s"}' "$(sed 's/\\/\\\\/g; s/"/\\"/g' | tr -d '\r\n' | tr '\t' ' ')"
}

_is_incompatible() {
    printf '%s' "$1" | grep -q '"is_compatible" *: *false'
}

# ------------------------------------------------------------------------------------------------------------ check

_check_topic() {
    _ct_rest=
    case $1 in "$_app".*) _ct_rest=${1#"$_app".} ;; esac
    if [ -z "$_ct_rest" ] ||
        ! printf '%s\n' "$_ct_rest" | grep -Eq '^[a-z0-9]+(-[a-z0-9]+)*\.[a-z0-9]+(-[a-z0-9]+)*$'; then
        _problem "topic $1: name must be $_app.<domain>.<event>, each part lower kebab-case (a-z, 0-9, -; no _)"
    fi
    if [ "$6" != - ] && [ ! -f "schemas/$6" ]; then
        _problem "topic $1: schemas/$6 not found"
    fi
}

_mode_check() {
    _each _check_topic
    for _schema in schemas/*.avsc; do
        [ -f "$_schema" ] || continue
        case $_values in *" ${_schema#schemas/} "*) ;; *) _problem "$_schema is not used by any topic" ;; esac
    done
    if [ -n "$_problems" ]; then
        printf '%s' "$_problems" >&2
        exit 1
    fi
    echo "topics.sh: no problems"
}

# ------------------------------------------------------------------------------------------------------------- list

_list_topic() {
    echo "$1 $2 $3 $4 $6"
    if [ "$7" = yes ]; then echo "$1.dlq $2 $DLQ_RETENTION_MS delete -"; fi
}

# ------------------------------------------------------------------------------------------------------------ apply

_kafka_tool() {
    if command -v "$1" >/dev/null 2>&1; then
        echo "$1"
    elif [ -x "/opt/kafka/bin/$1" ]; then
        echo "/opt/kafka/bin/$1"
    else
        echo "topics-lib: $1 not found on PATH or in /opt/kafka/bin" >&2
        return 1
    fi
}

# _apply_topic <name> <partitions> <retention.ms> <cleanup> <value>
_apply_topic() {
    if printf '%s\n' "$_existing" | grep -qxF "$1"; then
        _at_now=$("$_topics_tool" --bootstrap-server "$_bootstrap" --describe --topic "$1" </dev/null |
            sed -n 's/.*PartitionCount: *\([0-9][0-9]*\).*/\1/p' | head -n 1)
        if [ -z "$_at_now" ]; then
            echo "topics-lib: could not read the partitions of $1" >&2
            _failed=1
            return 0
        fi
        if [ "$_at_now" -lt "$2" ]; then
            echo "refused: $1 has $_at_now partitions on the broker and $2 in topics.sh. Adding partitions sends" \
                "existing keys to other partitions and breaks per-key ordering; keep $_at_now, or delete the topic" \
                "(and its data) and run apply again." >&2
            _failed=1
            return 0
        fi
        if [ "$_at_now" -gt "$2" ]; then
            echo "refused: $1 has $_at_now partitions on the broker and $2 in topics.sh; Kafka cannot remove" \
                "partitions. Keep $_at_now, or delete the topic (and its data) and run apply again." >&2
            _failed=1
            return 0
        fi
    elif ! "$_topics_tool" --bootstrap-server "$_bootstrap" --create --if-not-exists --topic "$1" \
        --partitions "$2" </dev/null; then
        echo "topics-lib: could not create $1" >&2
        _failed=1
        return 0
    fi
    if ! "$_configs_tool" --bootstrap-server "$_bootstrap" --alter --entity-type topics --entity-name "$1" \
        --add-config "retention.ms=$3,cleanup.policy=$4" </dev/null; then
        echo "topics-lib: could not set the configs of $1" >&2
        _failed=1
    fi
}

_mode_apply() {
    _topics_tool=$(_kafka_tool kafka-topics.sh) || exit 1
    _configs_tool=$(_kafka_tool kafka-configs.sh) || exit 1
    if ! _existing=$("$_topics_tool" --bootstrap-server "$_bootstrap" --list </dev/null); then
        echo "topics-lib: could not list the topics on $_bootstrap" >&2
        exit 1
    fi
    _wanted=$(_each _list_topic)
    _apply_ifs=$IFS
    IFS='
'
    for _line in $_wanted; do
        IFS=$_apply_ifs
        _apply_topic $_line
    done
    for _line in $_existing; do
        case $_line in _*) continue ;; esac
        printf '%s\n' "$_wanted" | cut -d ' ' -f 1 | grep -qxF "$_line" || echo "kept $_line: not in topics.sh"
    done
    IFS=$_apply_ifs
    exit $_failed
}

# --------------------------------------------------------------------------------------------------------- register

_register_topic() {
    [ "$6" != - ] || return 0
    _rt_subject="$1-value"
    _rt_body=$(_schema_body <"schemas/$6")
    # An error status (no body from wget) means the subject is new: nothing to be compatible with.
    if _rt_answer=$(wget -q -T 30 -O - --header "Content-Type: $CONTENT_TYPE" --post-data "$_rt_body" \
        "$_registry/compatibility/subjects/$_rt_subject/versions?verbose=true" 2>/dev/null) &&
        _is_incompatible "$_rt_answer"; then
        echo "schema $6 for $_rt_subject is incompatible:" >&2
        _print_messages "$_rt_answer" >&2
        _failed=1
        return 0
    fi
    if ! _rt_error=$(wget -T 30 -O /dev/null --header "Content-Type: $CONTENT_TYPE" --post-data "$_rt_body" \
        "$_registry/subjects/$_rt_subject/versions" 2>&1); then
        echo "could not register $_rt_subject (schemas/$6):" >&2
        printf '%s\n' "$_rt_error" >&2
        _failed=1
        return 0
    fi
    echo "registered schemas/$6 as $_rt_subject"
}

# ---------------------------------------------------------------------------------------------------- history-check

# _registry_call <method> <path> <body>: sets _status, and the answer is in $_tmp/answer.
_registry_call() {
    _status=$(curl -sS -o "$_tmp/answer" -w '%{http_code}' -X "$1" -H "Content-Type: $CONTENT_TYPE" \
        --data "$3" "$_registry$2" 2>"$_tmp/error") || _status=000
}

_set_compatibility() {
    _registry_call PUT "/config/$1" "{\"compatibility\":\"$2\"}"
    if [ "$_status" != 200 ]; then
        echo "could not set $1 to $2 (status $_status): $(cat "$_tmp/answer" "$_tmp/error")" >&2
        exit 1
    fi
}

# _versions_at_base <file in schemas/>: one <commit>:<path at that commit> per line, oldest first. `git log --follow`
# drops history across a rename when given --reverse, so the newest-first log is reversed here.
_versions_at_base() {
    git log --follow --format='commit %H' --name-only "$_base" -- "schemas/$1" >"$_tmp/log" || return 1
    awk '/^commit / { c = substr($0, 8); next } NF { n++; v[n] = c ":" $0 } END { for (i = n; i > 0; i--) print v[i] }' \
        "$_tmp/log"
}

# _value_at_base <topic>: the --value the topic had in topics.sh at <base_ref>, if any.
_value_at_base() {
    [ -s "$_tmp/topics-at-base.sh" ] || return 0
    (
        topic() {
            [ "${1:-}" = "$_vb_topic" ] || return 0
            while [ $# -gt 1 ]; do
                if [ "$1" = --value ]; then echo "$2"; return 0; fi
                shift
            done
        }
        _vb_topic=$1
        . "$_tmp/topics-at-base.sh"
    ) 2>/dev/null </dev/null | head -n 1
}

_history_topic() {
    [ "$6" != - ] || return 0
    _ht_subject="$1-value"
    _ht_file=$6
    if ! _ht_versions=$(_versions_at_base "$_ht_file"); then
        echo "could not read the history of schemas/$_ht_file at $_base" >&2
        exit 1
    fi
    if [ -z "$_ht_versions" ]; then
        # A topic whose --value moved to a new file is checked against the old file's history.
        _ht_old=$(_value_at_base "$1")
        case $_ht_old in
        ''|"$_ht_file"|*[!A-Za-z0-9._-]*) ;;
        *.avsc)
            if ! _ht_versions=$(_versions_at_base "$_ht_old"); then
                echo "could not read the history of schemas/$_ht_old at $_base" >&2
                exit 1
            fi
            [ -z "$_ht_versions" ] ||
                echo "$_ht_subject: schemas/$_ht_file is new; checking it against the history of schemas/$_ht_old" ;;
        esac
    fi
    if [ -z "$_ht_versions" ]; then
        echo "$_ht_subject: schemas/$_ht_file has no history at $_base"
        return 0
    fi
    _set_compatibility "$_ht_subject" NONE
    _ht_loaded=0
    _ht_ifs=$IFS
    IFS='
'
    for _ht_version in $_ht_versions; do
        # A commit that deleted the file has nothing to load.
        git cat-file -e "$_ht_version" 2>/dev/null || continue
        _registry_call POST "/subjects/$_ht_subject/versions" "$(git show "$_ht_version" | _schema_body)"
        case $_status in
        2*) _ht_loaded=$((_ht_loaded + 1)) ;;
        422) echo "skipped $_ht_version: the registry finds it invalid: $(cat "$_tmp/answer")" >&2 ;;
        *)
            echo "could not load $_ht_version into $_ht_subject (status $_status):" \
                "$(cat "$_tmp/answer" "$_tmp/error")" >&2
            _failed=1
            IFS=$_ht_ifs
            return 0 ;;
        esac
    done
    IFS=$_ht_ifs
    _set_compatibility "$_ht_subject" BACKWARD_TRANSITIVE
    if [ ! -f "schemas/$_ht_file" ]; then
        echo "topic $1: schemas/$_ht_file not found" >&2
        _failed=1
        return 0
    fi
    _registry_call POST "/compatibility/subjects/$_ht_subject/versions?verbose=true" \
        "$(_schema_body <"schemas/$_ht_file")"
    if [ "$_status" = 404 ] && [ "$_ht_loaded" -eq 0 ]; then
        echo "$_ht_subject: no version at $_base is a valid schema, nothing to check"
    elif [ "$_status" = 200 ] && _is_incompatible "$(cat "$_tmp/answer")"; then
        echo "schema $_ht_file for $_ht_subject is incompatible with its history at $_base:" >&2
        _print_messages "$(cat "$_tmp/answer")" >&2
        _failed=1
    elif [ "$_status" = 200 ]; then
        echo "$_ht_subject: compatible with its history at $_base"
    else
        echo "could not check $_ht_subject (status $_status): $(cat "$_tmp/answer" "$_tmp/error")" >&2
        _failed=1
    fi
}

_mode_history_check() {
    for _tool in git curl; do
        command -v "$_tool" >/dev/null 2>&1 || { echo "topics-lib: history-check needs $_tool" >&2; exit 1; }
    done
    if ! git rev-parse --verify --quiet "$_base^{commit}" >/dev/null; then
        echo "topics-lib: $_base is not a commit" >&2
        exit 1
    fi
    _tmp=$(mktemp -d) || exit 1
    trap 'rm -rf "$_tmp"' EXIT
    git show "$_base:$(git rev-parse --show-prefix)topics.sh" >"$_tmp/topics-at-base.sh" 2>/dev/null || :
    _each _history_topic
    exit $_failed
}

# ------------------------------------------------------------------------------------------------------------- main

case ${1:-} in
check) [ $# -eq 2 ] || _usage; _app=$2; _load; _mode_check ;;
list) [ $# -eq 1 ] || _usage; _load; _require_well_formed; _each _list_topic ;;
apply) [ $# -eq 2 ] || _usage; _bootstrap=$2; _load; _require_well_formed; _mode_apply ;;
register) [ $# -eq 2 ] || _usage; _registry=$2; _load; _require_well_formed; _each _register_topic; exit $_failed ;;
history-check) [ $# -eq 3 ] || _usage; _registry=$2; _base=$3; _load; _require_well_formed; _mode_history_check ;;
*) _usage ;;
esac
# keel:end kafka-topics-lib
