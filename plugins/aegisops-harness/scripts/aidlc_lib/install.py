"""Install what `config init` finds missing, so the pinned suite runs everything: gitleaks (Homebrew), and the spotless and
pitest Gradle plugins (added to build.gradle, then checked with `./gradlew testClasses`, and put back if Gradle refuses them).

Never runs in a gate: only `config init`, with no flags, calls it (`--no-install` skips it). Groovy build files only."""
import os
import re
import shutil
import subprocess
import urllib.request

# The newest release is asked for at install time (the plugins are not the project's secret: a public metadata file);
# the fallback is the last version that ran on Java 11 when the newest one is out of reach or Gradle refuses it.
METADATA = {
    'spotless': ('https://plugins.gradle.org/m2/com/diffplug/spotless/spotless-plugin-gradle/maven-metadata.xml', '6.25.0'),
    'pitest-plugin': ('https://plugins.gradle.org/m2/info/solidsoft/gradle/pitest/gradle-pitest-plugin/maven-metadata.xml', '1.15.0'),
    'pitest': ('https://repo1.maven.org/maven2/org/pitest/pitest/maven-metadata.xml', None),
    'pitest-junit5': ('https://repo1.maven.org/maven2/org/pitest/pitest-junit5-plugin/maven-metadata.xml', '1.2.1'),
}


def latest(name):
    """The release in the tool's maven-metadata.xml, or the fallback (None for no fallback)."""
    url, fallback = METADATA[name]
    try:
        with urllib.request.urlopen(url, timeout=10) as reply:
            found = re.search(r'<release>([^<]+)</release>', reply.read().decode('utf-8', 'replace'))
        return found.group(1) if found else fallback
    except (OSError, ValueError):
        return fallback


# Gradle's own last lines are the reason a plugin was refused; they travel up to the user.
def _run(argv, cwd, timeout):
    try:
        done = subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True, timeout=timeout)
        return done.returncode, (done.stdout + done.stderr)[-600:]
    except (OSError, subprocess.SubprocessError) as err:
        return 127, str(err)


def ratchet_ref(folder):
    """origin/<default branch> when it exists, so spotless judges only the files this change touches."""
    for ref in ('origin/HEAD', 'origin/main', 'origin/master'):
        code, _ = _run(['git', 'rev-parse', '--verify', '-q', ref], folder, 20)
        if code == 0:
            return 'origin/HEAD' if ref == 'origin/HEAD' else ref
    return None


def top_package(folder):
    """The first three segments of the first package under src/main/java ('com.tyme.tymex'), or None."""
    root = os.path.join(str(folder), 'src', 'main', 'java')
    for here, _, files in os.walk(root):
        if any(f.endswith('.java') for f in files):
            parts = os.path.relpath(here, root).split(os.sep)
            return '.'.join(parts[:3]) if parts != ['.'] else None
    return None


def _add_plugin(folder, plugin_id, versions, block, timeout):
    """Try each version (newest first) until Gradle accepts one."""
    why = 'no version'
    for version in versions:
        ok, why = _add_plugin_version(folder, plugin_id, version, block(version) if callable(block) else block, timeout)
        if ok:
            return True, ''
    return False, why


def _add_plugin_version(folder, plugin_id, version, block, timeout):
    """Edit build.gradle in place; (True, '') when the build still compiles its tests (`./gradlew testClasses`: a plugin can break dependency resolution), else put it back and (False, why)."""
    path = os.path.join(str(folder), 'build.gradle')
    if not os.path.isfile(path):
        return False, 'only a Groovy build.gradle is edited (build.gradle.kts: add it by hand)'
    original = open(path, encoding='utf-8').read()
    if not re.search(r'(?m)^\s*plugins\s*\{', original):
        return False, 'build.gradle has no plugins { } block to add it to'
    edited = re.sub(r'(?m)^(\s*plugins\s*\{[ \t]*\n)', rf"\1    id '{plugin_id}' version '{version}'\n", original, count=1)
    edited = edited.rstrip('\n') + '\n\n' + block
    open(path, 'w', encoding='utf-8').write(edited)
    gradlew = './gradlew' if os.path.isfile(os.path.join(str(folder), 'gradlew')) else 'gradle'
    code, out = _run([gradlew, 'testClasses', '-q'], folder, timeout)
    if code != 0:
        open(path, 'w', encoding='utf-8').write(original)
        return False, f'Gradle refused it and build.gradle was put back: {out.strip().splitlines()[-1] if out.strip() else code}'
    return True, ''


def ensure_tools(folder, plan, timeout=600):
    """Install the tool of each guardrail `plan` lacks. Returns (installed names, lines for the user about what failed)."""
    installed, problems = [], []
    guardrails = plan['guardrails']
    if guardrails['secrets'].startswith('none'):
        brew = shutil.which('brew')
        if brew and _run([brew, 'install', 'gitleaks'], folder, timeout)[0] == 0 and shutil.which('gitleaks'):
            installed.append('gitleaks')
        else:
            problems.append('gitleaks could not be installed (needs Homebrew: `brew install gitleaks`, or the release binary)')
    if guardrails['lint'].startswith('none'):
        ref = ratchet_ref(folder)
        block = ('spotless {\n' + (f"    ratchetFrom '{ref}'\n" if ref else '') +
                 '    java {\n        googleJavaFormat()\n    }\n}\n')
        ok, why = _add_plugin(folder, 'com.diffplug.spotless', _versions('spotless'), block, timeout)
        (installed.append('spotless') if ok else problems.append(f'spotless was not added: {why}'))
    if guardrails['mutation'].startswith('none'):
        package = top_package(folder)
        core, junit5 = latest('pitest'), latest('pitest-junit5')

        def block(version):  # the newest pitest core reads the newest bytecode, whichever plugin line runs it
            lines = ['pitest {']
            if core:
                lines.append(f"    pitestVersion = '{core}'")
            if junit5:
                lines.append(f"    junit5PluginVersion = '{junit5}'")
            if package:
                lines.append(f"    targetClasses = ['{package}.*']")
            return '\n'.join(lines + ['    timestampedReports = false', '    mutationThreshold = 50', '}', ''])
        ok, why = _add_plugin(folder, 'info.solidsoft.pitest', _versions('pitest-plugin'), block, timeout)
        (installed.append('pitest') if ok else problems.append(f'pitest was not added: {why}'))
    return installed, problems


def _versions(name):
    """[newest, fallback] without repeats."""
    newest, fallback = latest(name), METADATA[name][1]
    return [v for i, v in enumerate([newest, fallback]) if v and v not in [newest, fallback][:i]]
