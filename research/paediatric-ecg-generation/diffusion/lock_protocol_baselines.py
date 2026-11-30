"""Write protocol_baselines.json (Gate 3 pilot), locked before any baseline is trained. Run once."""
from pathlib import Path
import hashlib,json,datetime
ROOT=Path(__file__).resolve().parent;EXT=ROOT.parent/'baselines_ext';P=ROOT/'protocol_baselines.json'
assert not P.exists(),'already locked; amendments go in protocol_baselines_amendments.md'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
protocol={
 'locked_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'status':'Locked before training any baseline. Known at lock time: original A and B single-seed results; VCG simulator and ECGSYN reference results; GPU timing of the baselines (random inputs). Seeds-study results partly computed but not inspected for B vs baselines.',
 'question':'Gate 3 pilot: is our model B competitive with two published conditional ECG diffusion models, DiffuSETS (Patterns 2025) and SE-Diff (ICLR 2026), when all are trained on the same ZZU pediatric data and scored with the same measures? Where does each do better or worse?',
 'go_ahead_condition':'Run only if Gate 1 passes (protocol_seeds.json: B vs A28 overall "better").',
 'baselines':{'DiffuSETS':'github.com/PKUDigitalHealth/DiffuSETS @ c21c74b','SE-Diff':'github.com/ignite-abd/SE-Diff @ dd0a476',
  'licence_note':'Neither repository has a licence. Used unchanged for a research comparison only; not redistributed.'},
 'adaptations':'See baselines_ext/zzu_baselines.py docstring: same ZZU gen_train data; 12 leads at 102.4 Hz as in both papers; label vector replaces external-API text embeddings (no patient text sent off-site); heart rate at generation drawn from Stage 1 profiles exactly as for B; one shared ZZU VAE; SE-Diff simulator prior rebuilt with ECGSYN for sinus rhythms; their training loops and sampler unchanged; batch 2048 for SE-Diff (4096 does not fit 24 GB); best checkpoint if their loop saved one, else final.',
 'seeds':'One pilot seed each (20261028). B uses its 3 seeds from the seeds study.',
 'evaluation':'Generated 12-lead ECGs resampled to 500 Hz and scored with evaluate.py (unchanged, via evaluate_external.py) on the same 1,004 gen_val requests; five primary measures and patient bootstrap as in protocol_seeds.json.',
 'decision_rule':'Per measure: B better / baseline better / no clear difference, by the 95% CI of (B minus baseline). Gate 3 STOPS for a baseline if it is clearly better than B on 3 or more of 5 measures; otherwise PASS. A PASS against both is required before paying for a 3-seed baseline study.',
 'known_handicap':'Baselines generate at 102.4 Hz, upsampled to 500 Hz for measurement; fine timing features (QRS, PR) may be measured less precisely. Reported, not corrected.',
 'diagnostics':'diagnose.py breakdown by age band, rhythm and feature, descriptive only.',
 'sha256':{str(Path(p).relative_to(ROOT.parent)):sha(p) for p in [EXT/'zzu_baselines.py',EXT/'run_pilots.sh',ROOT/'evaluate.py',ROOT/'evaluate_external.py',ROOT/'compare.py',ROOT/'compare_baselines.py',ROOT/'diagnose.py',EXT/'zzu/requests.json']}}
P.write_text(json.dumps(protocol,indent=1));print('LOCKED',P,protocol['locked_utc'])
