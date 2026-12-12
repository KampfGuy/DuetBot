"""Steam / Proton helpers shared by Game Hub and Settings."""

import glob
import os
import re

import halcyon_ui as hui

GAMING_CONF = os.path.join(hui.CONFIG_DIR, "gaming.conf")
GAMING_DEFAULTS = {
    # Inside a VM there is no real Vulkan GPU, so Proton's DXVK would fall back
    # to the very slow CPU renderer. WineD3D translates to OpenGL instead,
    # which VirtualBox's VMSVGA 3D acceleration can run.
    "HALCYON_VM_OPENGL": "1",
    "HALCYON_GAMEMODE": "1",
    "HALCYON_MANGOHUD": "0",
}


# ------------------------------------------------------------ conf file
def load_conf():
    conf = dict(GAMING_DEFAULTS)
    try:
        with open(GAMING_CONF, encoding="utf-8") as fh:
            for line in fh:
                m = re.match(r"\s*(HALCYON_[A-Z_]+)=\"?([^\"\n]*)\"?", line)
                if m:
                    conf[m.group(1)] = m.group(2)
    except OSError:
        pass
    return conf


def save_conf(conf):
    os.makedirs(hui.CONFIG_DIR, exist_ok=True)
    with open(GAMING_CONF, "w", encoding="utf-8") as fh:
        fh.write("# Halcyon gaming options (read by halcyon-steam and "
                 "halcyon-game-run)\n")
        for k, v in sorted(conf.items()):
            fh.write(f'{k}="{v}"\n')


# ------------------------------------------------------------------ VDF
def vdf_loads(text):
    """Parse Valve KeyValues text into nested dicts."""
    tokens = re.findall(r'"((?:[^"\\]|\\.)*)"|([{}])', text)
    pos = 0

    def parse_obj():
        nonlocal pos
        obj = {}
        while pos < len(tokens):
            s, brace = tokens[pos]
            if brace == "}":
                pos += 1
                return obj
            key = s
            pos += 1
            if pos >= len(tokens):
                break
            vs, vb = tokens[pos]
            if vb == "{":
                pos += 1
                obj[key] = parse_obj()
            else:
                obj[key] = vs
                pos += 1
        return obj

    return parse_obj()


def vdf_dumps(obj, indent=0):
    out = []
    tab = "\t" * indent
    for k, v in obj.items():
        if isinstance(v, dict):
            out.append(f'{tab}"{k}"\n{tab}{{\n{vdf_dumps(v, indent + 1)}{tab}}}\n')
        else:
            out.append(f'{tab}"{k}"\t\t"{v}"\n')
    return "".join(out)


# ---------------------------------------------------------------- Steam
def steam_root():
    for path in ("~/.local/share/Steam", "~/.steam/steam", "~/.steam/debian-installation"):
        full = os.path.realpath(os.path.expanduser(path))
        if os.path.isdir(os.path.join(full, "steamapps")) or \
                os.path.isfile(os.path.join(full, "steam.sh")):
            return full
    return None


def steam_installed():
    return hui.have("steam") or os.path.exists("/usr/games/steam")


def steam_running():
    return bool(hui.run(["pgrep", "-x", "steam"]).strip())


def library_dirs(root):
    dirs = [os.path.join(root, "steamapps")]
    lf = os.path.join(root, "steamapps", "libraryfolders.vdf")
    try:
        data = vdf_loads(open(lf, encoding="utf-8", errors="replace").read())
        for entry in data.get("libraryfolders", {}).values():
            if isinstance(entry, dict) and "path" in entry:
                d = os.path.join(entry["path"], "steamapps")
                if d not in dirs:
                    dirs.append(d)
    except OSError:
        pass
    return dirs


def installed_games():
    root = steam_root()
    if not root:
        return []
    games = []
    skip = re.compile(r"Proton|Steam Linux Runtime|Steamworks Common", re.I)
    for lib in library_dirs(root):
        for acf in glob.glob(os.path.join(lib, "appmanifest_*.acf")):
            try:
                data = vdf_loads(open(acf, encoding="utf-8",
                                      errors="replace").read())
            except OSError:
                continue
            state = data.get("AppState", {})
            name = state.get("name")
            if name and not skip.search(name):
                games.append({"appid": state.get("appid"), "name": name,
                              "dir": os.path.join(lib, "common",
                                                  state.get("installdir", ""))})
    games.sort(key=lambda g: g["name"].lower())
    return games


def proton_all_enabled():
    root = steam_root()
    if not root:
        return False
    cfg = os.path.join(root, "config", "config.vdf")
    try:
        data = vdf_loads(open(cfg, encoding="utf-8", errors="replace").read())
    except OSError:
        return False
    steam = (data.get("InstallConfigStore", {}).get("Software", {})
             .get("Valve", {}).get("Steam", {}))
    return "0" in steam.get("CompatToolMapping", {})


def enable_proton_all(tool="proton_experimental"):
    """Turn on 'Steam Play for all other titles'. Steam must be closed."""
    root = steam_root()
    if not root:
        return False, "Start Steam once and sign in first."
    if steam_running():
        return False, "Quit Steam first (Steam ▸ Exit), then try again."
    cfg = os.path.join(root, "config", "config.vdf")
    try:
        data = vdf_loads(open(cfg, encoding="utf-8", errors="replace").read())
    except OSError:
        data = {}
    node = data
    for key in ("InstallConfigStore", "Software", "Valve", "Steam"):
        node = node.setdefault(key, {})
    mapping = node.setdefault("CompatToolMapping", {})
    mapping["0"] = {"name": tool, "config": "", "priority": "75"}
    os.makedirs(os.path.dirname(cfg), exist_ok=True)
    if os.path.exists(cfg):
        os.replace(cfg, cfg + ".halcyon-backup")
    with open(cfg, "w", encoding="utf-8") as fh:
        fh.write(vdf_dumps(data))
    return True, "Proton is now used for every Windows game."


# ------------------------------------------------------------- graphics
def gpu_renderer():
    out = hui.run(["glxinfo", "-B"])
    m = re.search(r"OpenGL renderer string:\s*(.+)", out)
    return m.group(1).strip() if m else "Unknown"


def gl_version():
    out = hui.run(["glxinfo", "-B"])
    m = re.search(r"OpenGL core profile version string:\s*(\S+)", out) or \
        re.search(r"OpenGL version string:\s*(\S+)", out)
    return m.group(1) if m else "?"


def vulkan_devices():
    out = hui.run(["vulkaninfo", "--summary"], timeout=10)
    return re.findall(r"deviceName\s*=\s*(.+)", out)


def hardware_vulkan():
    devs = vulkan_devices()
    return [d for d in devs if "llvmpipe" not in d.lower()]


def has_i386():
    return "i386" in hui.run(["dpkg", "--print-foreign-architectures"])
