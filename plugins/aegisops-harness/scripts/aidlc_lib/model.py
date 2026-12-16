"""The repository and the spec folder: git reads and every artifact, parsed once."""
from aidlc_lib.core import *  # noqa: F401,F403
from aidlc_lib.parsers import *  # noqa: F401,F403
from aidlc_lib.graph import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------ repository and spec

def repo_root(path):
    path = pathlib.Path(path).resolve()
    probe = path
    while not probe.is_dir() and probe != probe.parent:
        probe = probe.parent
    try:
        top = subprocess.run(['git', 'rev-parse', '--show-toplevel'], cwd=probe, capture_output=True, text=True,
                             timeout=30)
        if top.returncode == 0 and top.stdout.strip():
            return pathlib.Path(top.stdout.strip()).resolve()
    except (OSError, subprocess.SubprocessError):
        pass
    if path.parent.name == 'specs' and path.parent.parent.name == 'docs':
        return path.parents[2]
    return probe


class Repo:
    """A repository root with cached file listing, fingerprint and test-file contents.

    base: the ref the repository config is read from and the branch is compared with (CI passes the PR's base ref);
    default: the default branch."""

    def __init__(self, root, base=None):
        self.root = pathlib.Path(root).resolve()
        self.base = base

    def git(self, *args, stdin=None):
        try:
            return subprocess.run(['git', *args], cwd=self.root, capture_output=True, text=True, timeout=30,
                                  encoding='utf-8', errors='surrogateescape', input=stdin)
        except (OSError, subprocess.SubprocessError):
            return None

    def _z(self, *args):
        """NUL-separated git output as a list, or None when git fails."""
        result = self.git(*args)
        if result is None or result.returncode != 0:
            return None
        return [x for x in result.stdout.split('\0') if x]

    @cached_property
    def is_git(self):
        result = self.git('rev-parse', '--is-inside-work-tree')
        return result is not None and result.returncode == 0 and result.stdout.strip() == 'true'

    def rel(self, path):
        try:
            return pathlib.Path(path).resolve().relative_to(self.root).as_posix()
        except ValueError:
            return str(path)

    @cached_property
    def files(self):
        """Every tracked or untracked, not ignored file (repo-relative); a folder walk outside git."""
        listing = self._z('ls-files', '-z', '--cached', '--others', '--exclude-standard') if self.is_git else None
        if listing is not None:
            return sorted(set(listing))
        found = []
        for folder, dirs, names in os.walk(self.root):
            dirs[:] = sorted(d for d in dirs if not d.startswith('.') and not SKIP_DIRS.search(d + '/'))
            found += [self.rel(os.path.join(folder, name)) for name in names]
        return sorted(found)

    def code_changes(self):
        """Sorted repo-relative paths of uncommitted code (staged, modified or untracked): what `git status` lists
        outside docs, specs, changelogs and licences."""
        if not self.is_git:
            return []
        result = self.git('status', '--porcelain', '--untracked-files=all', '-z')
        if result is None or result.returncode != 0:
            return []
        entries = [e for e in result.stdout.split('\0') if e]
        paths = []
        for entry in entries:
            path = entry[3:]
            if entry[:1] in 'RC' or entry[1:2] in 'RC':
                continue  # the next entry is the rename's origin, not a change of its own
            paths.append(path)
        return sorted(p for p in paths if not NOT_CODE.search(p))

    @property
    def code_dirty(self):
        """Whether the working tree holds uncommitted code."""
        return bool(self.code_changes())

    # -- tests and specs ---------------------------------------------------------------------------------------
    @cached_property
    def test_texts(self):
        texts = {}
        for rel in self.files:
            if not rel.endswith(CODE_EXT) or re.search(r'(^|/)docs/specs/', rel):
                continue
            by_path = bool(TEST_PATH.search(rel) or rel.endswith('.feature'))
            if not by_path and not rel.endswith('.rs'):
                continue
            try:
                text = (self.root / rel).read_text(encoding='utf-8', errors='replace')
            except OSError:
                continue
            if by_path or RUST_TEST.search(text):  # Rust unit tests live in the file they test
                texts[rel] = text
        return texts

    def tests_referencing(self, req_id):
        pattern = id_pattern(req_id)
        return [rel for rel, text in self.test_texts.items() if pattern.search(text)]

    def branch(self):
        result = self.git('symbolic-ref', '--quiet', '--short', 'HEAD')
        return result.stdout.strip() if result is not None and result.returncode == 0 else None

    def default_branches(self):
        origin = self.git('symbolic-ref', '--quiet', '--short', 'refs/remotes/origin/HEAD')
        if origin is not None and origin.returncode == 0 and origin.stdout.strip():
            return {origin.stdout.strip().split('/', 1)[-1]}
        configured = self.git('config', 'init.defaultBranch')
        extra = {configured.stdout.strip()} if configured is not None and configured.stdout.strip() else set()
        return {'main', 'master'} | extra

    @cached_property
    def trusted_ref(self):
        """`base` when given, else the default branch as the remote has it (a session can commit to its local default
        branch, not move the remote's without a push), else the local one. None outside git or when none resolves."""
        if not self.is_git:
            return None
        names = [self.base] if self.base else [ref for name in sorted(self.default_branches())
                                               for ref in (f'origin/{name}', name)]
        for ref in names:
            if not ref or str(ref).startswith('-'):
                continue
            found = self.git('rev-parse', '--verify', '--quiet', f'{ref}^{{commit}}')
            if found is None or found.returncode != 0:
                continue
            if str(ref).startswith('origin/'):  # a tag or a local branch named `origin/x` would shadow the short name
                full = self.git('rev-parse', '--verify', '--quiet', f'refs/remotes/{ref}^{{commit}}')
                if full is None or full.returncode != 0 or full.stdout.strip() != found.stdout.strip():
                    continue
            return ref
        return None

    def has_origin(self):
        remotes = self.git('remote')
        return remotes is not None and remotes.returncode == 0 and 'origin' in remotes.stdout.split()

    def show(self, ref, rel):
        """The bytes of `rel` at `ref`, or None when it is not there."""
        try:
            result = subprocess.run(['git', 'show', f'{ref}:{rel}'], cwd=self.root, capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return None
        return result.stdout if result.returncode == 0 else None

    @cached_property
    def ignored_spec_dirs(self):
        """Spec folders whose README.md git ignores through a rule on docs/'s content (a global `docs/*`, say): on disk, never committed."""
        listing = self._z('ls-files', '-z', '--others', '--ignored', '--exclude-standard') if self.is_git else None
        found = {(self.root / rel).parent for rel in listing or [] if SPEC_README.search(rel)}
        # a folder ignored as a whole (build output, vendored code) is not ours; only a visible `docs/` with ignored content is
        return {d for d in found if self.git('check-ignore', '-q', '--no-index', '--', self.rel(d.parent.parent)).returncode == 1}

    @cached_property
    def spec_dirs_cached(self):
        dirs = {(self.root / rel).parent for rel in self.files if SPEC_README.search(rel)} | self.ignored_spec_dirs
        return sorted((d for d in dirs if (d / 'README.md').is_file()), key=lambda d: self.rel(d))

    def spec_dirs(self):
        """Spec folders (with a README.md) under any `docs/specs/` in the repository, git-ignored ones included (a gate fails them)."""
        return list(self.spec_dirs_cached)


class Spec:
    """One spec folder; every artifact is parsed once, on first use."""

    def __init__(self, path, repo=None):
        self.dir = pathlib.Path(path).resolve()
        self.repo = repo if repo is not None else Repo(repo_root(self.dir))
        self.slug = self.dir.name

    def label(self, name):
        return self.repo.rel(self.dir / name)

    def _parse(self, name, parser):
        """(data, findings); data is None when the file is missing or unreadable."""
        text, error = read_text(self.dir / name, self.label(name))
        if text is None:
            return None, [fail(error)] if error else []
        try:
            return parser(text, self.label(name))
        except Exception as err:  # a parser bug must surface as a finding, never as a traceback
            return None, [fail(f'{self.label(name)}: cannot be parsed ({err.__class__.__name__}: {err})')]

    def missing(self, name):
        return [] if (self.dir / name).is_file() else [fail(f'{self.label(name)}: missing')]

    @cached_property
    def readme(self):
        label = self.label('README.md')
        text, error = read_text(self.dir / 'README.md', label)
        if text is None:
            return {}, '', [fail(error or f'{label}: missing')]
        meta, _ = parse_frontmatter(text)
        if meta is None:
            return {}, text, [fail(f'{label}:1: no frontmatter (--- block with status:, key:, …)')]
        findings = []
        status = meta.get('status') or 'proposed'
        if status not in STAGES:
            findings.append(fail(f'{label}: {stage_problem(status)}'))
        return meta, text, findings

    @property
    def meta(self):
        return self.readme[0]

    @property
    def stage(self):
        return self.meta.get('status') or 'proposed'

    @property
    def key(self):
        key = self.meta.get('key', '')
        return key if KEY.match(key) else ''


    @cached_property
    def requirements(self):
        """(acceptance criteria of this spec or None, parse findings + spec_findings)."""
        text, error = read_text(self.dir / 'spec.md', self.label('spec.md'))
        if text is None:
            return None, [fail(error)] if error else self.missing('spec.md')
        try:
            criteria, findings = parse_spec(text, self.label('spec.md'), self.key or 'KEY')
        except Exception as err:  # a parser bug must surface as a finding, never as a traceback
            return None, [fail(f'{self.label("spec.md")}: cannot be parsed ({err.__class__.__name__}: {err})')]
        return criteria, findings + spec_findings(text, self.label('spec.md'), criteria)

    @cached_property
    def tasks(self):
        return self._parse('tasks.md', parse_tasks)

    @cached_property
    def review(self):
        return self._parse('review.md', parse_review)

    @cached_property
    def integrate(self):
        return self._parse('integrate.md', parse_integrate)

    @cached_property
    def learn(self):
        return self._parse('learn.md', parse_learn)

    @property
    def service(self):
        """The folder that holds this spec's `docs/specs/` (a service root in a monorepo, else the repository)."""
        nested = self.dir.parent.name == 'specs' and self.dir.parent.parent.name == 'docs'
        return self.dir.parents[2] if nested else self.repo.root

    @cached_property
    def config(self):
        """The repository config that applies to this spec (load_config), the service's own before the root's."""
        folders = [self.service] if self.repo.root in self.service.parents else []
        return load_config(self.repo, folders + [self.repo.root])

__all__ = [name for name in dir() if not name.startswith('__')]  # private names too: the layers above use them
