"""Generate a /proc output filter from definitions owned by this root provider."""
from pathlib import Path
import argparse
import json
import re
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument('output', type=Path)
parser.add_argument('--seed', action='store_true')
parser.add_argument('--objects', nargs='*', default=[])
parser.add_argument('--list', type=Path)
parser.add_argument('--nm', default='llvm-nm')
args = parser.parse_args()
# These live in kernel translation units instead of the provider objects.
names = set('''handle_selinux_setprocattr handle_selinux_inode_setxattr
handle_selinux_inode_post_setxattr handle_sel_write_context handle_sel_write_access
selinux_query_get selinux_query_set selinux_query_handler selinux_query_mutex
pagemap_susfs_hidden pagemap_susfs_fill do_execve_file_once selinux_inode_setxattr_419
selinux_inode_post_setxattr_419 selinux_setprocattr_419'''.split())
owned = set()
if not args.seed:
    assert args.objects, 'Provider objects are required for the shipping filter'
    for obj in args.objects:
        output = subprocess.check_output([args.nm, '--defined-only', '--format=posix', obj], text=True)
        for line in output.splitlines():
            # Accept both plain object lines and archive(member): prefixes.
            match = re.search(r'(?:^|\s)([A-Za-z_][A-Za-z0-9_.$]*)\s+([tTdDbBrRsSvVwW])(?:\s|$)', line)
            if match:
                owned.add(match[1])
    assert len(owned) > 100, 'Unexpectedly small provider definition list'
    names.update(owned)
names = sorted(names)
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text('/* Generated from provider-owned definitions. Internal kallsyms is unchanged. */\n'
    'static const char * const susfs_hidden_symbol_names[] = {\n' +
    ''.join('    '+json.dumps(name)+',\n' for name in names) + '};\n', encoding='utf8')
if args.list:
    args.list.write_text('\n'.join(names)+'\n', encoding='utf8')
print(json.dumps({'seed': args.seed, 'owned_symbol_count': len(owned), 'filter_count': len(names)}))
