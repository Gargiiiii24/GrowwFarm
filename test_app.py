import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import app


class FarmTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        storage = patch.object(app, 'folder', Path(temp.name))
        storage.start()
        self.addCleanup(storage.stop)
        with app.app.app_context():
            with app.database() as db:
                db.executescript(app.SCHEMA)
        self.client = app.app.test_client()
        self.user = dict(email='farmer@example.com', password='sample123', name='Demo', village='Satara')
        self.client.post('/api/register', json=self.user)
        self.job = dict(category='equipment', name='Tractor', village='Satara',
                        start='2099-01-01T10:00', quantity=2, cost=1)

    def test_login(self):
        self.client.post('/api/logout', json={})
        self.assertEqual(self.client.post('/api/jobs', json=self.job).status_code, 401)
        self.assertEqual(self.client.post('/api/login', json=self.user).status_code, 200)

    def test_pricing_and_duplicates(self):
        self.assertEqual(self.client.post('/api/jobs', json=self.job).json['cost'], 1600)
        self.assertEqual(self.client.post('/api/jobs', json=self.job).status_code, 409)

    def test_permissions(self):
        self.client.post('/api/jobs', json=self.job)
        result = self.client.post('/api/jobs/1', json={'status':'Completed'})
        self.assertEqual(result.status_code, 403)
        other = app.app.test_client()
        other.post('/api/register', json=dict(self.user,email='other@example.com'))
        self.assertEqual(other.get('/api/state').json['jobs'], [])
        self.assertEqual(other.post('/api/jobs/1', json={'status':'Cancelled'}).status_code, 404)
