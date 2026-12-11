from mgis2x_manager.jobs import JobRunner


def sync_runner(**kw):
    return JobRunner(spawn=lambda fn: fn(), **kw)


def test_ok_job_collects_items_and_progress_is_clamped():
    seen = {'p': [], 'log': [], 'res': None}
    r = sync_runner(on_progress=lambda f, l: seen['p'].append(f),
                    on_log=lambda m, e: seen['log'].append((m, e)),
                    on_finish=lambda res: seen.__setitem__('res', res))

    def work(ctx):
        ctx.progress(50)      # wrong scale is clamped, not shown as 5000 %
        ctx.progress(-1)
        ctx.progress(0.5, 'half')
        ctx.done('a', 'ok'); ctx.skip('b', 'empty'); ctx.fail('c', 'bad')
        ctx.log('hello')
    assert r.start('Export', work)
    res = seen['res']
    assert res.status == 'ok' and not r.busy
    assert seen['p'] == [1.0, 0.0, 0.5]
    assert ('hello', False) in seen['log']
    assert res.summary().startswith('Export: 1 done, 1 skipped, 1 failed')


def test_cancel_and_failure():
    r = sync_runner()
    r.start('A', lambda ctx: (r.cancel(), ctx.check_cancel()))
    assert r.last_result.status == 'cancelled'
    r.start('B', lambda ctx: 1 / 0)
    assert r.last_result.status == 'failed' and 'division' in r.last_result.error
    assert any(e for _, _, e in r.last_result.log)


def test_one_job_at_a_time():
    pending = []
    r = JobRunner(spawn=pending.append)
    assert r.start('A', lambda ctx: None)
    assert not r.start('B', lambda ctx: None)
    pending.pop()()
    assert r.start('C', lambda ctx: None)


def test_cancel_flag_reset_between_jobs():
    r = sync_runner()
    r.cancel()
    r.start('A', lambda ctx: ctx.check_cancel())
    assert r.last_result.status == 'ok'
