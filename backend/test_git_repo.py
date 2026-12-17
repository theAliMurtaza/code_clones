"""Unit and API tests for public Git repository coding-file extraction."""
import os
os.environ['DATABASE_URL'] = 'sqlite://'

import io
import unittest
import uuid
import zipfile
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import git_repo
import main
import models
from detector import run_detection


def _make_zip_bytes(entries: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
    return buf.getvalue()


class StructuralEngine:
    is_fine_tuned = False


class GitUrlParsingAndSecurityTests(unittest.TestCase):
    def test_parses_github_plain_dotgit_and_tree_urls(self):
        p1 = git_repo.parse_public_git_url('https://github.com/octocat/hello-world')
        self.assertEqual((p1.provider, p1.repo_name, p1.branch, p1.subpath), ('github', 'octocat/hello-world', None, ''))

        p2 = git_repo.parse_public_git_url('https://github.com/octocat/hello-world.git')
        self.assertEqual((p2.provider, p2.repo_name, p2.clone_url), ('github', 'octocat/hello-world', 'https://github.com/octocat/hello-world.git'))

        p3 = git_repo.parse_public_git_url('https://github.com/octocat/hello-world/tree/dev/src/core')
        self.assertEqual((p3.provider, p3.repo_name, p3.branch, p3.subpath), ('github', 'octocat/hello-world', 'dev', 'src/core'))

    def test_parses_gitlab_nested_group_and_bitbucket_urls(self):
        gl = git_repo.parse_public_git_url('https://gitlab.com/org/sub/service/-/tree/main/pkg')
        self.assertEqual((gl.provider, gl.repo_name, gl.branch, gl.subpath), ('gitlab', 'org/sub/service', 'main', 'pkg'))

        bb = git_repo.parse_public_git_url('https://bitbucket.org/team/repo/src/release/app')
        self.assertEqual((bb.provider, bb.repo_name, bb.branch, bb.subpath), ('bitbucket', 'team/repo', 'release', 'app'))

    def test_rejects_unsafe_schemes_credentials_and_local_hosts(self):
        for bad_url in [
            'file:///etc/passwd',
            'ssh://git@github.com/org/repo.git',
            'https://user:pass@github.com/org/repo',
            '--upload-pack=touch /tmp/pwn',
            'https://github.com/only-owner',
        ]:
            with self.subTest(url=bad_url):
                with self.assertRaises(git_repo.GitRepoError):
                    git_repo.parse_public_git_url(bad_url)

        for private_host in ['localhost', '127.0.0.1', '169.254.169.254', '10.0.0.1', '192.168.1.5', 'service.local']:
            with self.subTest(host=private_host):
                with self.assertRaises(git_repo.GitRepoError):
                    git_repo._validate_public_host(private_host)

    def test_rejects_subpath_traversal(self):
        with self.assertRaises(git_repo.GitRepoError):
            git_repo.parse_public_git_url('https://github.com/org/repo', subpath_override='../secrets')


class ZipExtractionTests(unittest.TestCase):
    def test_extracts_supported_coding_files_and_skips_non_source(self):
        archive = _make_zip_bytes({
            'demo-main/README.md': '# Readme',
            'demo-main/src/a.py': 'def add(x, y):\n    return x + y\n',
            'demo-main/src/b.java': 'class B { int f() { return 1; } }\n',
            'demo-main/src/c.h': 'int sum(int a, int b);\n',
            'demo-main/node_modules/pkg/index.py': 'ignored = True\n',
            'demo-main/.git/hooks/pre-commit.py': 'ignored = True\n',
            'demo-main/docs/diagram.png': 'binary',
        })
        files, skipped, truncated = git_repo._extract_from_zip_bytes(
            archive_bytes=archive,
            supported_extensions=['.py', '.java', '.c', '.h'],
            max_file_bytes=1024 * 1024,
            max_files=100,
        )
        self.assertFalse(truncated)
        self.assertEqual([f.path for f in files], ['src/a.py', 'src/b.java', 'src/c.h'])
        self.assertEqual(skipped, 4)

    def test_respects_subpath_include_paths_and_max_files(self):
        archive = _make_zip_bytes({
            'repo-main/pkg/one.py': 'x = 1\n',
            'repo-main/pkg/two.py': 'y = 2\n',
            'repo-main/other/three.py': 'z = 3\n',
        })
        files, _, _ = git_repo._extract_from_zip_bytes(
            archive_bytes=archive,
            supported_extensions=['.py'],
            max_file_bytes=1024 * 1024,
            max_files=100,
            subpath='pkg',
            include_paths={'pkg/two.py'},
        )
        self.assertEqual([f.path for f in files], ['pkg/two.py'])

        limited, _, truncated = git_repo._extract_from_zip_bytes(
            archive_bytes=archive,
            supported_extensions=['.py'],
            max_file_bytes=1024 * 1024,
            max_files=2,
        )
        self.assertEqual(len(limited), 2)
        self.assertTrue(truncated)


class GitApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
        models.Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine)
        self.user = models.User(id=uuid.uuid4(), email='gituser@example.com', name='Git User', hashed_password='unused')
        with self.sessions() as db:
            db.add(self.user)
            db.commit()
            db.refresh(self.user)
            db.expunge(self.user)

        def get_db():
            with self.sessions() as db:
                yield db

        main.app.dependency_overrides[main.get_db] = get_db
        main.app.dependency_overrides[main.get_current_user] = lambda: self.user
        self.session_patch = patch.object(main, 'SessionLocal', self.sessions)
        self.detection_patch = patch.object(
            main, 'run_detection',
            side_effect=lambda files, threshold, **kwargs: run_detection(files, threshold, engine=StructuralEngine(), **kwargs),
        )
        self.session_patch.start()
        self.detection_patch.start()
        self.client = TestClient(main.app)

    def tearDown(self):
        self.client.close()
        self.session_patch.stop()
        self.detection_patch.stop()
        main.app.dependency_overrides.clear()
        self.engine.dispose()

    def test_extract_and_detect_from_public_git_repo_endpoints(self):
        code_a = 'def compute(x, y):\n    return x + y\n'
        code_b = 'def calculate(a, b):\n    return a + b\n'
        archive = _make_zip_bytes({
            'sample-main/README.md': '# Sample',
            'sample-main/src/a.py': code_a,
            'sample-main/src/b.py': code_b,
        })

        with patch.object(git_repo, '_validate_public_host', return_value=None), \
             patch.object(git_repo, '_download_bytes_bounded', return_value=archive):
            extract_res = self.client.post('/api/git/extract', json={
                'repo_url': 'https://github.com/example/sample',
            })
            self.assertEqual(extract_res.status_code, 200, extract_res.text)
            body = extract_res.json()
            self.assertEqual(body['repo_name'], 'example/sample')
            self.assertEqual(body['file_count'], 2)
            self.assertEqual(body['skipped_count'], 1)
            self.assertEqual([f['path'] for f in body['files']], ['src/a.py', 'src/b.py'])

            detect_res = self.client.post('/api/detect/git', json={
                'repo_url': 'https://github.com/example/sample',
                'threshold': 0.75,
            })
            self.assertEqual(detect_res.status_code, 202, detect_res.text)
            job_id = detect_res.json()['job_id']

            detail = self.client.get(f'/api/jobs/{job_id}').json()
            self.assertEqual(detail['status'], 'done', detail)
            self.assertEqual(set(detail['files']), {'src/a.py', 'src/b.py'})
            self.assertEqual(detail['total_pairs'], 1)
            self.assertEqual(detail['type2_count'], 1)

            src = self.client.get(f'/api/jobs/{job_id}/source', params={'path': 'src/a.py'})
            self.assertEqual(src.status_code, 200)
            self.assertEqual(src.json()['content'], code_a)

    def test_private_url_returns_400(self):
        res = self.client.post('/api/git/extract', json={'repo_url': 'http://127.0.0.1/org/repo'})
        self.assertEqual(res.status_code, 400, res.text)


if __name__ == '__main__':
    unittest.main()
