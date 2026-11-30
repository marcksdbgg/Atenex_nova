"""Synthetic lower-level FT integration; no model load, real fits, GPU or outcomes."""

import ast
import copy
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import train_legal_laya_controller as ft


def source_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def upstream_normalizer():
    """Execute the exact pinned helper AST without importing models or torch."""
    core_root = Path(__file__).resolve().parents[3] / 'inputs/core-preparation'
    if not core_root.exists():
        core_root = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/pilot240-laya-controller-preparation-v1')
    source = core_root / 'code/laya-package/laya/agent.py'
    assert ft.sha256(source) == ft.read(core_root/'freeze.json')['files']['code/laya-package/laya/agent.py']
    tree = ast.parse(source.read_text())
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_fix_tokenizer_config')
    namespace = {'os': os, 'json': json, 'tempfile': tempfile, 'warnings': warnings}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), namespace)  # noqa: S102 - exact hash-pinned local helper
    return namespace['_fix_tokenizer_config']


@pytest.fixture
def fixture(tmp_path):
    scripts = Path(__file__).resolve().parents[1]
    core = source_module('_test_ft_core', scripts / 'run_legal_laya_controller.py')
    helper = source_module('_test_ft_fakes', scripts / 'tests/test_run_legal_laya_controller.py')
    base = tmp_path / 'original-base'
    core.write(base / 'rl_agent_config.json', {'temperature': [1., 1., 1.], 'temperature_by_options': {},
                                            'max_len': 1024, 'head_max_len': 256})
    (base / 'model.safetensors').write_bytes(b'synthetic weights; never parsed')
    core.write(base / 'encoder/config.json', {'fake': True})
    core.write(base / 'tokenizer/tokenizer_config.json', {'fake': True})
    expected = ft.file_hashes(core, base)
    assignments = {'t0': 'train', 't1': 'train', 't2': 'train', 't3': 'train', 'teacher': 'teacher_validation',
                   **{f'v{i:02}': 'tuning_validation' for i in range(30)}}
    features = {cid: helper.vector(i) for i, (cid, role) in enumerate(assignments.items()) if role in core.ROLES}
    values = {'epochs': 8, 'micro_batch': 2, 'grad_accum': 8, 'encoder_lr': 1e-5, 'head_lr': 1e-4,
              'min_lr': 1e-6, 'weight_decay': .01, 'grad_clip': 1., 'loss': 'soft-ce',
              'shuffle_options': ['choice'], 'option_layout': None, 'freeze_encoder': False,
              'calib_max': 0, 'calib_frac': 0., 'seed_values': [418, 419, 420], 'max_len': 2048,
              'head_max_len': 512, 'amp': True, 'gradient_checkpointing': True, 'log_every': 0,
              'label_smoothing': 0., 'eval_data': None}
    folds = [{'fold_id': i, 'case_ids': [f'v{j:02}' for j in range(i*10, (i+1)*10)],
              'group_ids': [f'g{j:02}' for j in range(i*10, (i+1)*10)]} for i in range(3)]
    specs = {'tab': helper.tabular(), 'tab_design': {'feature_names': helper.FEATURES,
             'unobservable_features': helper.FEATURES[:6]}, 'questions': helper.question(),
             'assignments': assignments, 'features': features, 'folds': folds,
             'design': {'fine_tuning': {'config': values}},
             'checkpoint': {'files': [{'relative_path': p, 'sha256': s} for p,s in expected.items()]}}
    results = {}
    for model in ('BGE','QWEN'):
        results[model] = {}
        for cid in features:
            depth = (0,20,50,100)[int(cid[1:]) % 4]
            for d in core.LABEL_DEPTH.values():
                complete = d >= depth
                results[model][cid,d] = {'case_id': cid, 'role': assignments[cid],
                  'answerability': 'answerable', 'depth': d, 'coverage': {'cc': complete, 'cei': 1. if complete else .5},
                  'used_tokens': 100}
    data = {'assignments': assignments, 'features': {**features,'teacher': {'forbidden': True}},
            'labels': dict.fromkeys(features,'answerable'), 'results': results,
            'result_pins': {'BGE': {'synthetic': True},'QWEN': {'synthetic': True}}}
    return core,helper,specs,data,base


class FakeAdamW:
    def step(self):
        return None


class FakeModel:
    def __init__(self):
        self.locations = []
    def to(self, device):
        self.locations.append(device)


class FakeAPI:
    class TrainConfig:
        def __init__(self, **values):
            self.__dict__.update(values)
        def validate(self):
            assert self.calib_frac == self.calib_max == 0
            assert self.eval_data is None

    def __init__(self):
        self.rows = []
        self.models = []
        self.configs = []
        self.skipped = {}
        self.fail = None

    def load_checkpoint(self, path):
        if self.fail == 'load':
            raise RuntimeError('synthetic load failure')
        model = FakeModel()
        self.models.append(model)
        return model,object(),ft.read(Path(path)/'rl_agent_config.json')

    def items_from_rows(self,tok,rows,max_len,head_max_len,label_smoothing):
        assert (max_len,head_max_len,label_smoothing) == (2048,512,0.)
        self.rows.append(copy.deepcopy(rows))
        labels = ('KEEP_0','RERANK_20','RERANK_50','RERANK_100')
        return [{'qtype': 0, 'k': 4, 'target': [float(k == r['expected']['route']) for k in labels]} for r in rows],self.skipped

    @staticmethod
    def _forward(model,batch,device,amp,detach_encoder):
        return None

    def train_model(self,model,tok,items,cfg,device,max_len,head_max_len,on_epoch_end,parallel):
        self.configs.append(copy.deepcopy(cfg.__dict__))
        if self.fail == 'before_step':
            raise RuntimeError('before any update')
        optimizer = FakeAdamW()
        losses = []
        for epoch in range(cfg.epochs):
            for start in range(0,len(items),cfg.micro_batch):
                batch = {'input_ids': SimpleNamespace(shape=(min(cfg.micro_batch,len(items)-start),100))}
                self._forward(model,batch,device,True,False)
            optimizer.step()
            if self.fail == 'after_step':
                raise RuntimeError('after a completed update')
            losses.append(.5)
            on_epoch_end(epoch,.5)
        assert parallel is False
        return losses

    def save_checkpoint(self,model,tok,cfg,path):
        if self.fail == 'export':
            raise RuntimeError('export failed')
        path = Path(path)
        ft.write(path/'rl_agent_config.json',cfg)
        (path/'model.safetensors').write_bytes(b'synthetic export')
        ft.write(path/'encoder/config.json',{'fake':True})
        ft.write(path/'tokenizer/tokenizer_config.json',{'tokenizer_class':'TokenizersBackend',
            'backend':'tokenizers','is_local':True,'extra_special_tokens':['<synthetic>']})


def fake_torch():
    return SimpleNamespace(manual_seed=lambda _: None, device=lambda name:SimpleNamespace(type=name),
                           optim=SimpleNamespace(AdamW=FakeAdamW),cuda=SimpleNamespace(empty_cache=lambda:None))


def runtime(core,helper,api=None):
    class Synthetic(ft.NativeRuntime):
        synthetic = True
        def serving(self,export,expected,destination):
            assert self.model is None, 'Training model must release before serving reload'
            class Serving(helper.FakeBackend):
                def save(self,path,identity):
                    ft.write(path,{'synthetic':True,'identity':identity})
            return Serving()
    return Synthetic(core,Path('/synthetic'),api or FakeAPI(),fake_torch(),upstream_normalizer())


def test_config_fixed_for_all_seeds_and_no_internal_split(fixture):
    _,_,specs,_,_ = fixture
    for seed in ft.SEEDS:
        values = ft.config_values(specs['design'],seed)
        assert values['seed'] == seed and values['shuffle_options'] == ('choice',)
        assert (values['epochs'],values['micro_batch'],values['grad_accum']) == (8,2,8)
        assert values['encoder_lr'] == 1e-5 and values['head_lr'] == 1e-4
        assert values['calib_frac'] == values['calib_max'] == 0
        assert values['amp'] is values['gradient_checkpointing'] is True
    assert ft.work_plan(168,ft.config_values(specs['design'],418))['optimizer_step_opportunities'] == 88
    with pytest.raises(ValueError):ft.config_values(specs['design'],True)


def test_train_rows_only_features_and_train_targets(fixture):
    core,_,specs,data,_ = fixture
    targets,_ = specs['tab'].training_targets(data,'BGE')
    ids,rows = ft.make_rows(core,specs,targets)
    assert ids == ['t0','t1','t2','t3']
    assert [r['expected']['route'] for r in rows] == list(core.LABEL_DEPTH)
    assert all(set(json.loads(r['state'])) == {'features'} for r in rows)
    for cid in ('teacher','v00'):
        with pytest.raises(ValueError):ft.make_rows(core,specs,{cid:0})


def test_full_synthetic_three_seed_lower_level_export_reload_calibration(fixture,tmp_path):
    core,helper,specs,data,base = fixture
    made=[]
    def factory():
        r=runtime(core,helper);made.append(r);return r
    original=ft.file_hashes(core,base)
    result=ft.run_loaded(core,specs,data,base,tmp_path/'run',factory)
    assert len(made) == len(result['seeds']) == 3
    assert result['training_executed'] is False and result['teacher_evaluated'] is False
    assert [r['seed'] for r in result['seeds']] == [418,419,420]
    assert all(r['status'] == 'evaluated' for r in result['seeds'])
    assert len({id(r.api.models[0]) for r in made}) == 3
    assert all(r.stats['optimizer_steps_returned'] == 8 for r in made)
    assert all(r.stats['forward_returns'] == 16 and r.stats['items_processed'] == 32 for r in made)
    assert all(r.stats['epochs_completed'] == list(range(8)) for r in made)
    assert all(len(r.api.rows[0]) == 4 for r in made)
    assert ft.file_hashes(core,base) == original
    for seed in result['seeds']:
        assert seed['training_executed'] is False and seed['work_is_synthetic'] is True
        assert set(seed['train_case_ids']) == {'t0','t1','t2','t3'}
        assert [c['controller'] for c in seed['evaluation']['controllers']] == ['C-LAYA-FT-RAW','C-LAYA-FT']
        assert 'exported_files' in seed and seed['evaluation']['neural_training_executed'] is False
        receipt = seed['export_normalization']
        assert receipt['before']['metadata']['tokenizer_class'] == 'TokenizersBackend'
        assert receipt['after']['metadata']['tokenizer_class'] == 'PreTrainedTokenizerFast'
        assert receipt['after']['sha256'] == seed['exported_files']['tokenizer/tokenizer_config.json']
        assert receipt['idempotent'] is receipt['applied_before_export_hashes'] is True


def test_teacher_and_tuning_features_do_not_enter_fit(fixture,tmp_path):
    core,helper,specs,data,base=fixture
    calls=[]
    def factory():
        r=runtime(core,helper);calls.append(r);return r
    ft.run_loaded(core,specs,data,base,tmp_path/'first',factory)
    first=[copy.deepcopy(r.api.rows) for r in calls];calls.clear()
    changed=copy.deepcopy(data);changed['features']['teacher']={'gold':'must not read'}
    changed['labels']['teacher']='out_of_scope'
    changed_specs=copy.copy(specs);changed_specs['features']=copy.deepcopy(specs['features'])
    for cid,role in specs['assignments'].items():
        if role=='tuning_validation':changed_specs['features'][cid]=helper.vector(10**9)
    ft.run_loaded(core,changed_specs,changed,base,tmp_path/'second',factory)
    assert first == [r.api.rows for r in calls]


@pytest.mark.parametrize('stage',['load','before_step','after_step','export'])
def test_partial_failures_preserve_actual_work_and_source(fixture,tmp_path,stage):
    core,helper,specs,data,base=fixture
    api=FakeAPI();api.fail=stage
    original_step,original_forward=FakeAdamW.step,api._forward
    r=runtime(core,helper,api);r.synthetic=False
    selection=specs['tab'].select_specialist(data)
    targets,_=specs['tab'].training_targets(data,'BGE');ids,rows=ft.make_rows(core,specs,targets)
    original=ft.file_hashes(core,base)
    record=ft.fit_seed(core,specs,data,selection,ids,rows,ft.config_values(specs['design'],418),base,original,tmp_path/'seed',r)
    assert record['status']=='seed_failed'
    assert record['training_executed'] is (stage in ('after_step','export'))
    assert record['training_attempted'] is (stage!='load')
    assert ft.file_hashes(core,base)==original
    assert FakeAdamW.step is original_step and api._forward is original_forward


def test_skipped_items_cannot_silently_reduce_training(fixture,tmp_path):
    core,helper,specs,data,base=fixture
    api=FakeAPI();api.skipped={'invalid_target':1}
    r=runtime(core,helper,api);selection=specs['tab'].select_specialist(data)
    targets,_=specs['tab'].training_targets(data,'BGE');ids,rows=ft.make_rows(core,specs,targets)
    record=ft.fit_seed(core,specs,data,selection,ids,rows,ft.config_values(specs['design'],418),base,ft.file_hashes(core,base),tmp_path/'seed',r)
    assert record['status']=='seed_failed' and r.stats['train_api_entered'] is False
    assert record['training_executed'] is False


def test_single_class_unknown_specialist_and_runtime_init_never_fit(fixture,tmp_path):
    core,_,specs,data,base=fixture
    def forbidden():raise AssertionError('must not initialize')
    changed=copy.deepcopy(data)
    changed['results']['QWEN']['v00',100]['coverage']={'cc':None,'cei':None}
    assert ft.run_loaded(core,specs,changed,base,tmp_path/'unknown',forbidden)['status']=='specialist_unavailable'
    for model in ('BGE','QWEN'):
        for cid,role in data['assignments'].items():
            if role=='train':
                for d in core.LABEL_DEPTH.values():data['results'][model][cid,d]['coverage']={'cc':True,'cei':1.}
    assert ft.run_loaded(core,specs,data,base,tmp_path/'class',forbidden)['status']=='not_fitted_no_targets_or_single_class'


def test_cli_help_does_not_import_models_or_read_outcomes(tmp_path):
    script=Path(ft.__file__)
    code=(f"import runpy,sys\nsys.argv=[{str(script)!r},'--help']\n"
          "try:runpy.run_path(sys.argv[0],run_name='__main__')\n"
          "except SystemExit as e:assert e.code==0\n"
          "assert 'torch' not in sys.modules and 'laya' not in sys.modules\n")
    env=dict(os.environ)
    if env.get('LD_LIBRARY_PATH'):env['LD_LIBRARY_PATH']=':'.join(str(Path(p).resolve()) for p in env['LD_LIBRARY_PATH'].split(':'))
    result=subprocess.run([sys.executable,'-I','-B','-c',code],cwd=tmp_path,env=env,capture_output=True,text=True,check=True)
    assert 'preflight' in result.stdout


def test_bad_core_pin_rejected_before_import(tmp_path):
    ft.write(tmp_path/'freeze.json',{'files':{}})
    with pytest.raises(ValueError):ft.load_core(tmp_path)


def test_exact_upstream_tokenizer_normalization_and_strict_reload_guard(fixture,tmp_path,monkeypatch):
    core,helper,specs,_,_=fixture
    r=runtime(core,helper)
    r.cfg={'temperature':[1.,1.,1.]}
    exported=tmp_path/'export'
    receipt=r.export(exported,ft.config_values(specs['design'],418),{'synthetic':True})
    assert receipt['changed_files']==['tokenizer/tokenizer_config.json']
    assert receipt['helper']['name']=='_fix_tokenizer_config'
    assert receipt['before']['metadata']=={'tokenizer_class':'TokenizersBackend',
        'backend':'tokenizers','is_local':True,'extra_special_tokens':['<synthetic>']}
    assert receipt['after']['metadata']=={'tokenizer_class':'PreTrainedTokenizerFast',
        'extra_special_tokens':{'extra_0':'<synthetic>'}}
    expected=ft.file_hashes(core,exported)
    def load(path,**kwargs):
        upstream_normalizer()(path)
        return SimpleNamespace(cfg={})
    monkeypatch.setattr(core,'import_laya',lambda *a,**k:(SimpleNamespace(load=load),None))
    monkeypatch.setattr(core.LayaBackend,'check',lambda self:None)
    core.LayaBackend(Path('/synthetic'),exported,expected,tmp_path/'valid',frozen_package=True)
    assert ft.file_hashes(core,tmp_path/'valid/checkpoint')==expected
    def altered(path,**kwargs):
        value=load(path,**kwargs)
        ft.write(Path(path)/'tokenizer/tokenizer_config.json',{'unexpected':'later mutation'})
        return value
    monkeypatch.setattr(core,'import_laya',lambda *a,**k:(SimpleNamespace(load=altered),None))
    with pytest.raises(ValueError,match='Local load changed checkpoint files'):
        core.LayaBackend(Path('/synthetic'),exported,expected,tmp_path/'invalid',frozen_package=True)
    assert ft.file_hashes(core,exported)==expected


def test_export_without_normalizer_fails_explicitly(fixture,tmp_path):
    core,helper,specs,_,_=fixture
    r=runtime(core,helper);r.cfg={};r.normalizer=None
    with pytest.raises(ValueError,match='normalizer is required'):
        r.export(tmp_path/'export',ft.config_values(specs['design'],418),{})


def test_runtime_initialization_failure_is_not_a_successful_fit(fixture,tmp_path):
    core,_,specs,data,base=fixture
    def fail():raise RuntimeError('API unavailable')
    result=ft.run_loaded(core,specs,data,base,tmp_path/'run',fail)
    assert len(result['seeds'])==3 and result['training_executed'] is False
    assert all(r['stage']=='runtime_initialization' for r in result['seeds'])


def test_uncertain_optimizer_failure_preserves_unknown_and_restores_hooks(fixture,tmp_path,monkeypatch):
    core,helper,specs,data,base=fixture
    def fail_step(self):raise RuntimeError('optimizer failed before return')
    monkeypatch.setattr(FakeAdamW,'step',fail_step)
    original=FakeAdamW.step
    r=runtime(core,helper);r.synthetic=False
    targets,_=specs['tab'].training_targets(data,'BGE');ids,rows=ft.make_rows(core,specs,targets)
    record=ft.fit_seed(core,specs,data,specs['tab'].select_specialist(data),ids,rows,
        ft.config_values(specs['design'],418),base,ft.file_hashes(core,base),tmp_path/'seed',r)
    assert record['training_executed'] is None
    assert record['work']['optimizer_step_attempts']==1 and record['work']['optimizer_steps_returned']==0
    assert FakeAdamW.step is original


def test_calibration_persistence_failure_keeps_export_and_evaluation(fixture,tmp_path):
    core,helper,specs,data,base=fixture
    r=runtime(core,helper)
    def serving(export,expected,destination):
        class Broken(helper.FakeBackend):
            def save(self,*args):raise RuntimeError('failed calibration persistence')
        return Broken()
    r.serving=serving
    targets,_=specs['tab'].training_targets(data,'BGE');ids,rows=ft.make_rows(core,specs,targets)
    record=ft.fit_seed(core,specs,data,specs['tab'].select_specialist(data),ids,rows,
        ft.config_values(specs['design'],418),base,ft.file_hashes(core,base),tmp_path/'seed',r)
    assert record['status']=='seed_failed' and record['exported_files']
    assert record['evaluation']['controllers'][1]['controller']=='C-LAYA-FT'


def fake_receipt(core,helper,specs):
    report=core.tokenizer_preflight(specs,helper.TinyTokenizer(),helper.TinySequenceBuilder())
    ids=sorted(c for c,role in specs['assignments'].items() if role=='train')
    report.update(mode='FT_tokenizer_and_identity_only',ft_script_sha256='FT',core_script_sha256=ft.CORE_SHA,
        core_pin=ft.CORE_PIN,synthetic_placeholder_labels=True,real_routing_targets_read=False,
        train_case_ids=ids,training_items_constructed=len(ids),training_item_permutations_checked=len(ids)*4,
        training_state_hashes={c:__import__('hashlib').sha256(core.serialize_features(
            specs['features'][c],specs['tab_design']['feature_names'],specs['tab_design']['unobservable_features']).encode()).hexdigest() for c in ids},
        configs={str(seed):ft.config_values(specs['design'],seed) for seed in ft.SEEDS})
    return json.loads(json.dumps(report))


@pytest.mark.parametrize('defect',[None,'status','core','script','teacher','count','state','config'])
def test_preflight_receipt_roundtrip_and_tamper(fixture,defect):
    core,helper,specs,_,_=fixture
    receipt=fake_receipt(core,helper,specs)
    ft.validate_preflight(core,receipt,specs,'FT')
    if defect=='status':receipt['status']='Planned'
    elif defect=='core':receipt['core_pin']='other'
    elif defect=='script':receipt['ft_script_sha256']='other'
    elif defect=='teacher':receipt['train_case_ids'][0]='teacher'
    elif defect=='count':receipt['training_items_constructed']=True
    elif defect=='state':receipt['training_state_hashes']['t0']='wrong'
    elif defect=='config':receipt['configs']['418']['calib_frac']=.1
    if defect is None:ft.validate_preflight(core,receipt,specs,'FT')
    else:
        with pytest.raises(ValueError):ft.validate_preflight(core,receipt,specs,'FT')
