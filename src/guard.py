"""The apps are only ever read. This makes sure of it: Python reports every attempt to
write, delete, start a program or go online before it happens (an "audit hook"), and
everything outside this tool's own data/apps/, data/scans/ and out/ is refused. It covers all code
in this program, also readers added later, and cannot be switched off while it runs."""
import os
import sys

HOME = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
WRITABLE = [os.path.normcase(os.path.join(HOME, *d)) for d in (("data", "apps"), ("data", "scans"), ("out",))]
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
# event: where its "relative to an open folder" argument is
HOSTS = set()  # only lookup.py fills it
CHANGES = {"os.mkdir": 2, "os.remove": 1, "os.rmdir": 1}
NEVER = {
    "os.rename", "os.link", "os.symlink", "os.truncate", "os.chmod", "os.chown", "os.chflags", "os.lockf", "os.utime",
    "os.setxattr", "os.removexattr", "shutil.rmtree", "shutil.move", "shutil.copyfile", "shutil.copymode", "shutil.copystat",
    "shutil.copytree", "shutil.chown", "shutil.unpack_archive", "shutil.make_archive", "sqlite3.connect",
    "subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty", "os.startfile", "os.startfile/2",
    "pty.spawn", "_winapi.CreateProcess", "ctypes.dlopen", "socket.connect", "socket.bind", "socket.sendto", "socket.sendmsg",
    "socket.getaddrinfo", "socket.gethostbyname", "urllib.Request",
}


class Refused(PermissionError):
    pass


def writable(path):
    real = os.path.normcase(os.path.realpath(os.fsdecode(path)))  # follows links
    return any(real == d or real.startswith(d + os.sep) for d in WRITABLE)


def watch(event, args):
    if event == "open":
        path, _, flags = args
        if isinstance(path, int) or not (flags or 0) & WRITE_FLAGS or writable(path):
            return
    elif event in CHANGES:
        path = args[0]
        if args[CHANGES[event]] in (-1, None) and writable(path):
            return
    elif HOSTS and event == "socket.getaddrinfo" and args[0] in HOSTS:
        return
    elif HOSTS and event == "socket.connect" and args[1][1] == 443:
        return  # the name was checked when it was looked up
    elif HOSTS and event == "urllib.Request" and args[0].startswith(tuple(f"https://{h}/" for h in HOSTS)):
        return
    elif event in NEVER:
        path = args[0] if args else ""
    else:
        return
    raise Refused(f"Refused, nothing was changed: {event} {path}. This tool only reads the apps.")


def install(files=None, hosts=()):
    """files, hosts: only for lookup.py, which may write its one file and ask these hosts, and nothing else."""
    if files is not None:
        WRITABLE[:] = [os.path.normcase(os.path.join(HOME, f)) for f in files]
    HOSTS.update(hosts)
    sys.dont_write_bytecode = True
    sys.addaudithook(watch)
