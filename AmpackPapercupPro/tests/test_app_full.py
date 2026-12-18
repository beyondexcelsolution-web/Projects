import os
os.environ['AMPACK_TESTING'] = '1'
import tempfile
import shutil
import app
import backup_manager
import firebase_sync
import gdrive_backup
import sqlite3
import updater
import version
from unittest.mock import patch, MagicMock


def test_half_paisa_rounding_and_presets():
    assert app.round_up_half_paisa(0.270) == 0.270
    assert app.round_up_half_paisa(0.271) == 0.275
    assert app.round_up_half_paisa(0.275) == 0.275
    assert app.round_up_half_paisa(0.276) == 0.280
    assert app.round_up_half_paisa(0.279) == 0.280
    assert app.round_up_half_paisa(0.280) == 0.280

    rb, presets = app.build_allowed_price_presets(0.309, 0.010, 0.050)
    assert rb == 0.310
    assert presets[:4] == [0.32, 0.325, 0.33, 0.335]

    # Bottom gross weight arbitrary decimal formatting & GSM sorting
    assert app.format_bottom_weight(0.000654) == '0.000654'
    assert app.format_bottom_weight(0.42) == '0.42'
    assert app.format_bottom_weight(0.0) == '0'

    papers_unsorted = [
        {'id': 1, 'name': 'Alpha Paper', 'gsm': 210.0},
        {'id': 2, 'name': 'Zebra Paper', 'gsm': 90.0},
        {'id': 3, 'name': 'Mid Paper', 'gsm': 150.0},
    ]
    assert [p['gsm'] for p in app._sort_papers(papers_unsorted)] == [90.0, 150.0, 210.0]

    cups_unsorted = [
        {'id': 1, 'name': 'A Cup', 'gsm': 210.0, 'paper_name': 'Alpha'},
        {'id': 2, 'name': 'Z Cup', 'gsm': 90.0, 'paper_name': 'Zebra'},
        {'id': 3, 'name': 'M Cup', 'gsm': 150.0, 'paper_name': 'Mid'},
    ]
    assert [c['gsm'] for c in app._sort_cups(cups_unsorted)] == [90.0, 150.0, 210.0]


def test_dashboard_and_updates_backup_apis():
    app.app.testing = True
    app.init_db()
    client = app.app.test_client()

    r = client.get('/')
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert 'Ampack' in html and 'Papercup Pro' in html
    assert 'updatesBackupTab' in html
    assert 'Local Folder Backup' in html
    assert 'Google Drive Backup' in html

    # Updates check endpoint
    ru = client.get('/api/updates/check')
    assert ru.status_code == 200
    uj = ru.get_json()
    assert uj['success'] is True
    assert uj['current_version'] == version.APP_VERSION
    assert isinstance(uj.get('release_history'), list)

    # Progress endpoint
    rp = client.get('/api/updates/progress')
    assert rp.status_code == 200

    # Google Drive status endpoint
    rg = client.get('/api/backup/gdrive/status')
    assert rg.status_code == 200
    gj = rg.get_json()
    assert 'connected' in gj and 'folder_name' in gj

    # Local backup + restore round-trip on an isolated temp folder (without touching user settings)
    orig_settings = backup_manager.load_backup_settings()
    tmp_dir = tempfile.mkdtemp(prefix='ampack_bk_test_')
    try:
        rcfg = client.post('/api/backup/local/config', json={'local_folder': tmp_dir, 'local_daily_enabled': True})
        assert rcfg.status_code == 200 and rcfg.get_json()['success'] is True

        rrun = client.post('/api/backup/local/run')
        assert rrun.status_code == 200
        rj = rrun.get_json()
        assert rj['success'] is True
        bk_file = rj['backup']['filename']
        assert os.path.exists(rj['backup']['path'])

        rst = client.get('/api/backup/local/status')
        assert rst.status_code == 200
        stj = rst.get_json()
        assert any(b['filename'] == bk_file for b in stj['local_backups'])

        # Pre-update mandatory auto-backup check
        ok_pre, msg_pre, res_pre = backup_manager.run_pre_update_full_backup(app.DB_PATH)
        assert ok_pre is True
        assert res_pre['internal'] is not None
        assert res_pre['local_folder'] is not None

        # Test restore from that verified backup
        rrest = client.post('/api/backup/local/restore', json={'filename': bk_file, 'source': 'local'})
        assert rrest.status_code == 200 and rrest.get_json()['success'] is True
    finally:
        backup_manager.save_backup_settings(orig_settings)
        shutil.rmtree(tmp_dir, ignore_errors=True)

    # Export .db endpoint & Firebase status endpoint
    rdb = client.get('/api/backup/export-db')
    assert rdb.status_code == 200
    assert rdb.data[:16] == b'SQLite format 3\x00'

    rfb = client.get('/api/sync/firebase/status')
    assert rfb.status_code == 200
    fb_json = rfb.get_json()
    assert fb_json['success'] is True
    assert 'firebase_url' not in fb_json and 'sync_code' not in fb_json and 'auth_secret' not in fb_json

    rt = client.get('/api/trial')
    assert rt.status_code == 200 and rt.get_json()['status'] == 'LICENSED'


def test_firebase_two_way_merge_mocked():
    orig_fb = firebase_sync.load_firebase_settings()
    tmp_dir = tempfile.mkdtemp(prefix='ampack_fb_test_')
    tmp_db = os.path.join(tmp_dir, 'test_sync.db')
    try:
        conn = sqlite3.connect(tmp_db)
        conn.execute('''CREATE TABLE paper_masters (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, gsm REAL NOT NULL,
            paper_rate_kg REAL DEFAULT 104.0, gst_rate_kg REAL DEFAULT 10.0, freight_rate_kg REAL DEFAULT 2.0,
            sync_uuid TEXT, updated_at_ms INTEGER DEFAULT 0
        )''')
        conn.execute('''CREATE TABLE cup_sizes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, gsm REAL NOT NULL,
            sample_pcs INTEGER DEFAULT 50, sample_weight_kg REAL DEFAULT 0.077,
            production_per_day INTEGER DEFAULT 90000, working_days_month INTEGER DEFAULT 25,
            paper_rate_kg REAL DEFAULT 104.0, gst_rate_kg REAL DEFAULT 10.0, freight_rate_kg REAL DEFAULT 2.0,
            conversion_cost REAL DEFAULT 0.120, selected_selling_rate REAL DEFAULT 0.320,
            finished_cup_weight_gm REAL DEFAULT 1.850, bottom_gross_weight_gm REAL DEFAULT 0.0, bottom_rate_kg REAL DEFAULT 0.0,
            min_selling_margin REAL DEFAULT 0.010, max_selling_margin REAL DEFAULT 0.090,
            min_margin_paise INTEGER DEFAULT 1, max_margin_paise INTEGER DEFAULT 9,
            paper_id INTEGER, polybag_id INTEGER, carton_id INTEGER,
            sync_uuid TEXT, updated_at_ms INTEGER DEFAULT 0
        )''')
        conn.execute('''CREATE TABLE polybag_masters (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, length_inch REAL DEFAULT 0,
            width_inch REAL DEFAULT 0, line_type TEXT DEFAULT 'Single Line', packing_count INTEGER DEFAULT 50,
            sleeves_count INTEGER DEFAULT 100, cup_size_id INTEGER, sync_uuid TEXT, updated_at_ms INTEGER DEFAULT 0
        )''')
        conn.execute('''CREATE TABLE carton_masters (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, length_inch REAL DEFAULT 0,
            breadth_inch REAL DEFAULT 0, height_inch REAL DEFAULT 0, box_capacity INTEGER DEFAULT 4000,
            polybag_sleeves INTEGER DEFAULT 40, cups_per_packet INTEGER DEFAULT 100,
            box_rate REAL DEFAULT 55.0, cup_size_id INTEGER, sync_uuid TEXT, updated_at_ms INTEGER DEFAULT 0
        )''')
        conn.execute('''CREATE TABLE saved_costings (
            id INTEGER PRIMARY KEY AUTOINCREMENT, cup_size_id INTEGER, cup_name TEXT NOT NULL,
            gsm REAL NOT NULL, paper_name TEXT DEFAULT '', sample_pcs INTEGER DEFAULT 50,
            sample_weight_kg REAL DEFAULT 0.077, production_per_day INTEGER DEFAULT 90000,
            working_days_month INTEGER DEFAULT 25, paper_rate_kg REAL DEFAULT 104.0,
            gst_rate_kg REAL DEFAULT 10.0, freight_rate_kg REAL DEFAULT 2.0, conversion_cost REAL DEFAULT 0.120,
            selected_selling_rate REAL DEFAULT 0.320, finished_cup_weight_gm REAL DEFAULT 1.850,
            bottom_gross_weight_gm REAL DEFAULT 0.0, bottom_rate_kg REAL DEFAULT 0.0,
            unit_cost REAL DEFAULT 0.0, profit_per_cup REAL DEFAULT 0.0, monthly_profit REAL DEFAULT 0.0,
            notes TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            sync_uuid TEXT, updated_at_ms INTEGER DEFAULT 0
        )''')
        conn.execute("INSERT INTO paper_masters (name, gsm, paper_rate_kg, sync_uuid, updated_at_ms) VALUES ('150 GSM Local', 150, 104.0, 'uuid-p-loc', 2000)")
        conn.commit()
        conn.close()

        firebase_sync.save_firebase_settings({
            'firebase_url': 'https://mock-demo-rtdb.firebaseio.com',
            'sync_code': 'ampack_test',
            'auth_secret': ''
        })
        remote_snapshot = {
            'paper_masters': {
                'uuid-p-rem': {
                    'name': '175 GSM Mobile', 'gsm': 175.0,
                    'paper_rate_kg': 108.0, 'gst_rate_kg': 10.0, 'freight_rate_kg': 2.0,
                    'sync_uuid': 'uuid-p-rem', 'updated_at_ms': 3000
                }
            }
        }
        mock_get = MagicMock(status_code=200)
        mock_get.json.return_value = remote_snapshot
        mock_patch = MagicMock(status_code=200)
        before_ver = firebase_sync.get_live_status()['data_version']
        with patch('firebase_sync.requests.get', return_value=mock_get), \
             patch('firebase_sync.requests.patch', return_value=mock_patch) as p_call:
            ok, msg, stats = firebase_sync.sync_now(tmp_db)
            assert ok is True, msg
            assert stats['pulled'] >= 1
            assert stats['pushed'] >= 1
            assert p_call.called
        after_ver = firebase_sync.get_live_status()['data_version']
        assert after_ver > before_ver

        conn2 = sqlite3.connect(tmp_db)
        names = [r[0] for r in conn2.execute("SELECT name FROM paper_masters").fetchall()]
        conn2.close()
        assert '150 GSM Local' in names and '175 GSM Mobile' in names
    finally:
        firebase_sync.save_firebase_settings(orig_fb)
        shutil.rmtree(tmp_dir, ignore_errors=True)


def test_edit_delete_unlink_and_bottom_precision():
    tmp_dir = tempfile.mkdtemp(prefix='ampack_crud_test_')
    orig_db = app.DB_PATH
    try:
        app.DB_PATH = os.path.join(tmp_dir, 'crud_test.db')
        app.app.testing = True
        app.init_db()
        client = app.app.test_client()

        p_res = client.post('/api/paper', json={
            'name': "Zebra 90 GSM", 'gsm': 90, 'paper_rate_kg': 102, 'gst_rate_kg': 10, 'freight_rate_kg': 2
        })
        assert p_res.status_code == 200
        pid = p_res.get_json()['id']

        c_res = client.post('/api/size', json={
            'name': "Test Cup 'Quote\"", 'paper_id': pid, 'gsm': 90,
            'sample_pcs': 50, 'sample_weight_kg': 0.088, 'finished_cup_weight_gm': 2.1,
            'bottom_gross_weight_gm': 0.000654, 'bottom_rate_kg': 95.0,
            'conversion_cost': 0.12, 'production_per_day': 90000, 'working_days_month': 25
        })
        assert c_res.status_code == 200
        cup = c_res.get_json()
        cid = cup['id']
        assert abs(cup['bottom_gross_weight_gm'] - 0.000654) < 1e-9

        pb_res = client.post('/api/polybag', json={
            'length': 6.25, 'width': 18.0, 'line_type': 'Single Line', 'packing_qty': 50, 'packet_qty': 100, 'cup_id': cid
        })
        assert pb_res.status_code == 200
        pbid = pb_res.get_json()['id']

        ct_res = client.post('/api/carton', json={
            'length': 15.25, 'breadth': 16.0, 'height': 23.0, 'polybag_sleeves': 80, 'cups_per_packet': 50, 'rate': 45.0, 'cup_id': cid
        })
        assert ct_res.status_code == 200
        ctid = ct_res.get_json()['id']

        # Edit cup & carton freely
        upd_c = client.put(f'/api/size/{cid}', json={'bottom_gross_weight_gm': 0.000321})
        assert upd_c.status_code == 200
        assert abs(upd_c.get_json()['bottom_gross_weight_gm'] - 0.000321) < 1e-9

        # Delete attached Carton & Polybag freely without any dependency block
        assert client.delete(f'/api/carton/{ctid}').status_code == 200
        assert client.delete(f'/api/polybag/{pbid}').status_code == 200
        cup_after = client.get(f'/api/size/{cid}').get_json()
        assert cup_after['has_carton'] is False and cup_after['has_polybag'] is False

        # Delete attached Paper & Cup freely
        assert client.delete(f'/api/paper/{pid}').status_code == 200
        assert client.delete(f'/api/size/{cid}').status_code == 200
    finally:
        app.DB_PATH = orig_db
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == '__main__':
    test_half_paisa_rounding_and_presets()
    test_dashboard_and_updates_backup_apis()
    test_firebase_two_way_merge_mocked()
    test_edit_delete_unlink_and_bottom_precision()
    print("ALL FULL APP + UPDATE + BACKUP + FIREBASE SYNC TESTS PASSED!")
