"""What a repository can run, read from its build files: the stack, the Gradle test tasks, the tools on hand.

Used by `config init` (no flags: write a config that runs every kind of test the build has) and by the config loader
(warn when a test task is not pinned). It reads text; it never runs a build."""
import os
import re
import shutil

GRADLE_FILES = ('build.gradle', 'build.gradle.kts')
SLOW_NAME = re.compile(r'(integration|perf|load|stress|benchmark|e2e|endtoend|mutation|pitest)', re.I)
# `task x(type: Test)`, `task x(type: Test) {`, `tasks.register('x', Test)`, `tasks.register<Test>("x")`, `val x by tasks.registering(Test::class)`
TASK_PATTERNS = (
    re.compile(r'\btask\s+[\'"]?(\w+)[\'"]?\s*\(\s*type\s*:\s*Test\b'),
    re.compile(r'\btasks\.(?:register|create)\s*\(\s*[\'"](\w+)[\'"]\s*,\s*Test\b'),
    re.compile(r'\btasks\.(?:register|create)\s*<\s*Test\s*>\s*\(\s*"(\w+)"'),
    re.compile(r'\bval\s+(\w+)\s+by\s+tasks\.registering\s*\(\s*Test::class'),
)
MARKERS = (('java', ('build.gradle', 'build.gradle.kts', 'pom.xml')), ('node', ('package.json',)), ('go', ('go.mod',)),
           ('rust', ('Cargo.toml',)), ('php', ('composer.json',)), ('python', ('pyproject.toml', 'requirements.txt', 'setup.py')))


SUGGEST = {
    'spotless': "lint: add the Gradle plugin `id 'com.diffplug.spotless' version '<latest>'` to build.gradle",
    'pitest': "mutation: add the Gradle plugin `id 'info.solidsoft.pitest' version '<latest>'` to build.gradle",
    'gitleaks': 'secrets: install gitleaks (`brew install gitleaks`, or the release binary on Linux)',
}


def build_file(folder):
    for name in GRADLE_FILES:
        path = os.path.join(str(folder), name)
        if os.path.isfile(path):
            try:
                with open(path, encoding='utf-8', errors='replace') as handle:
                    return name, handle.read()
            except OSError:
                return name, ''
    return None, ''


def stack_of(folder):
    """The first stack whose marker file is in `folder`, or None."""
    for stack, names in MARKERS:
        if any(os.path.isfile(os.path.join(str(folder), name)) for name in names):
            return stack
    return None


def gradle_test_tasks(folder):
    """['test', 'cucumber', ...]: `test` first (when the build is a Gradle one), then every task declared as a Test type."""
    name, text = build_file(folder)
    if name is None:
        return []
    found = []
    for pattern in TASK_PATTERNS:
        found += [m.group(1) for m in pattern.finditer(text)]
    return ['test'] + sorted(set(found) - {'test'})


def gradle_plan(folder):
    """The commands a Gradle repository needs to run every kind of test it has, with the tools it can name.

    {'fast': {...}, 'slow': {...} or None, 'layers': {...}, 'guardrails': {...}, 'needs': [...]}"""
    _, text = build_file(folder)
    tasks = gradle_test_tasks(folder)
    fast = [t for t in tasks if not SLOW_NAME.search(t)]
    slow = [t for t in tasks if SLOW_NAME.search(t)]
    lint = 'spotlessCheck' if re.search(r'spotless', text) else None
    mutation = 'pitest' if re.search(r'pitest', text) else None
    secrets = 'gitleaks' if shutil.which('gitleaks') else None
    fast_cmd = ' '.join(['./gradlew'] + (['spotlessCheck'] if lint else []) + fast)
    if secrets:
        fast_cmd += (" && (d=$(mktemp -d) && trap 'rm -rf \"$d\"' EXIT && git archive -o \"$d/head.tar\" HEAD && "
                     "tar -xf \"$d/head.tar\" -C \"$d\" && rm \"$d/head.tar\" && gitleaks dir \"$d\")")
    slow_tasks = slow + (['pitest'] if mutation else [])
    layers = {}
    for t in tasks:
        pattern = 'test-results/test/' if t == 'test' else f'test-results/{t}/'
        layers[t.lower()] = {'pattern': pattern, 'tier': 'slow'} if t in slow else pattern
    reason = lambda tool: f'none — {tool} is not set up in {build_file(folder)[0]}'
    return {'fast': {'cmd': fast_cmd, 'junit': 'build/test-results/**/*.xml'},
            'slow': {'cmd': ' '.join(['./gradlew'] + slow_tasks),
                     'junit': 'build/test-results/**/*.xml' if slow else 'none — pitest judges by its exit code (mutationThreshold) '
                              'and writes no JUnit report'} if slow_tasks else None,
            'layers': layers,
            'guardrails': {'lint': lint or reason('spotless'),
                           'secrets': secrets or 'none — gitleaks is not installed here',
                           'mutation': mutation or reason('pitest')},
            'tasks': tasks,
            'suggest': [hint for hint, present in ((SUGGEST['spotless'], lint), (SUGGEST['pitest'], mutation),
                                                    (SUGGEST['gitleaks'], secrets)) if not present]}


def unpinned_gradle_tasks(folder, commands):
    """The Gradle Test tasks the build declares that no pinned command names (`test` is run by any `gradlew ... test`)."""
    text = ' '.join(commands)
    if 'gradlew' not in text and 'gradle' not in text:
        return []
    return [t for t in gradle_test_tasks(folder) if not re.search(rf'(?<![\w-]){re.escape(t)}(?![\w-])', text)]
