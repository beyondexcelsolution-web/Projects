import os
import tempfile
import shutil
import app
import backup_manager
import gdrive_backup
import updater
import version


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


def test_dashboard_and_updates_backup_apis():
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


if __name__ == '__main__':
    test_half_paisa_rounding_and_presets()
    test_dashboard_and_updates_backup_apis()
    print("ALL FULL APP + UPDATE + BACKUP TESTS PASSED!")
