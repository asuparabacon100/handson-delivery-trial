// Knowvel が配るものを、学生の Codespace に反映する（テンプレートの .devcontainer/knowvel.mjs から呼ばれる）。
// 何度実行しても同じ結果になるように書く。
//
// 場所ごとの扱い：
//   Knowvel の場所（毎回、配布元とまるごと同じにする）
//     資料/                      … materials/ と完全に一致させる（無いファイルは消す）
//     ~/.claude/CLAUDE.md         … claude/CLAUDE.md で上書き
//     ~/.claude/settings.json     … claude/settings.json で上書き
//     .vscode/settings.json       … vscode-settings.json で上書き
//     .knowvel/server.mjs         … server.mjs で上書きして、コミットする（--watch で自動的に起動し直す）
//     .git/info/exclude の中の Knowvel の区画 … git-exclude.txt で上書き（コミットしないものの一覧）
//   作る場所の初期ファイル（starter/ にあるもの。基本は index.html だけ）
//     ・Knowvel が配った版（starter.json の history か、今の版）と中身が同じなら、今の版に替える
//     ・学生が変えていたら触らない
//     ・starter.json の resetId が、まだこのリポジトリで済んでいない値なら、1回だけ強制的に今の版にする
//       （先に今の中身をコミットして残す。済んだことは .knowvel/state.json に書いてコミットする）
//     ・替えたら、そのファイルだけを自動でコミットする
//   それ以外（学生が作ったファイル、美術館の資料など）には触らない。
//
//   node run.mjs selftest … 入口（knowvel.mjs）が新しい版を使ってよいかを確かめるときに呼ぶ
//   node run.mjs start / attach … 起動のたび・接続のたび（同じことをする）
import { createHash } from 'node:crypto';
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, lstatSync, mkdirSync, openSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

if (process.argv[2] === 'selftest') process.exit(0);

const here = dirname(fileURLToPath(import.meta.url));
const home = homedir();
const workspace = process.env.KNOWVEL_WORKSPACE ?? process.cwd();
const kHome = process.env.KNOWVEL_HOME ?? join(home, '.knowvel');
const phase = process.argv[2] ?? 'start';
const version = readFileSync(join(here, 'VERSION'), 'utf8').trim();
const report = [];
const log = (msg) => console.log(`[knowvel ${version}] ${msg}`);
const note = (msg) => {
  report.push(msg);
  log(msg);
};

const hash = (buf) => createHash('sha256').update(buf).digest('hex');
const readJson = (file, fallback) => {
  try {
    return JSON.parse(readFileSync(file, 'utf8'));
  } catch {
    return fallback;
  }
};
/** 中身が違うときだけ書く（同じなら触らない。--watch の再起動や、ファイルの変更の通知を無駄に起こさない） */
function put(file, content) {
  mkdirSync(dirname(file), { recursive: true });
  const buf = Buffer.from(content);
  if (existsSync(file) && lstatSync(file).isFile() && readFileSync(file).equals(buf)) return false;
  if (existsSync(file) && !lstatSync(file).isFile()) rmSync(file, { recursive: true, force: true });
  writeFileSync(file, buf);
  return true;
}
function step(name, fn) {
  try {
    fn();
  } catch (error) {
    note(`${name}: 失敗（続ける）: ${error.message}`);
  }
}
const git = (...args) =>
  spawnSync('git', ['-c', 'user.name=Knowvel', '-c', 'user.email=knowvel@example.invalid', ...args], {
    cwd: workspace,
    encoding: 'utf8',
    timeout: 20_000,
  });

// 指定したファイルだけをコミットする（学生がほかにステージしているものは含めない）。
// コミットするものが無い（すでにコミット済みの中身と同じ）ときは、残せているので成功とみなす。
function commit(paths, message) {
  if (!existsSync(join(workspace, '.git'))) return false;
  const status = git('status', '--porcelain', '--', ...paths);
  if (status.status === 0 && status.stdout.trim() === '') return true;
  const add = git('add', '-f', '--', ...paths);
  const result = add.status === 0 ? git('commit', '-q', '-m', message, '--', ...paths) : add;
  return result.status === 0;
}

// ---- Knowvel の場所 -------------------------------------------------------

// プレビューのサーバーは作る場所の .knowvel/server.mjs（テンプレートに最初の版があり、ここで上書きする）。
// 入口が --watch で起動しているので、書き換えると自動で起動し直す。git で管理されているので、替えたらコミットする。
function server() {
  const rel = '.knowvel/server.mjs';
  const changed = put(join(workspace, rel), readFileSync(join(here, 'server.mjs')));
  if (changed && !commit([rel], 'プレビューのサーバーを更新')) note('サーバー: 自動のコミットに失敗した（ファイルは替えた）');
  log(`サーバー: ${changed ? '更新した' : '変更なし'}`);
}

function claude() {
  const a = put(join(home, '.claude', 'CLAUDE.md'), readFileSync(join(here, 'claude', 'CLAUDE.md')));
  const b = put(join(home, '.claude', 'settings.json'), readFileSync(join(here, 'claude', 'settings.json')));
  log(`Claude Code の設定: ${a || b ? '更新した' : '変更なし'}`);
}

function vscode() {
  const changed = put(join(workspace, '.vscode', 'settings.json'), readFileSync(join(here, 'vscode-settings.json')));
  log(`VS Code の設定: ${changed ? '更新した' : '変更なし'}`);
}

// .git/info/exclude（このリポジトリの中だけで効く、コミットしないものの一覧）の Knowvel の区画を書き直す
function gitExclude() {
  const file = join(workspace, '.git', 'info', 'exclude');
  if (!existsSync(join(workspace, '.git'))) return;
  const start = '# knowvel:start（この区画は Knowvel が毎回書き直す）';
  const end = '# knowvel:end';
  const ours = readFileSync(join(here, 'git-exclude.txt'), 'utf8').trim();
  const text = existsSync(file) ? readFileSync(file, 'utf8') : '';
  const kept = text.replace(new RegExp(`\\n?${start.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}[\\s\\S]*?${end}\\n?`), '\n').replace(/\n+$/, '');
  put(file, `${kept ? `${kept}\n` : ''}${start}\n${ours}\n${end}\n`);
}

// 資料/ を materials/ と完全に一致させる
function materials() {
  const src = join(here, 'materials');
  const dest = join(workspace, '資料');
  const counts = { written: 0, removed: 0 };
  const sync = (s, d) => {
    if (existsSync(d) && !lstatSync(d).isDirectory()) rmSync(d, { force: true });
    mkdirSync(d, { recursive: true });
    const want = new Map(readdirSync(s, { withFileTypes: true }).map((e) => [e.name, e]));
    for (const name of readdirSync(d)) {
      if (!want.has(name)) {
        rmSync(join(d, name), { recursive: true, force: true });
        counts.removed++;
      }
    }
    for (const [name, entry] of want) {
      if (entry.isDirectory()) sync(join(s, name), join(d, name));
      else if (put(join(d, name), readFileSync(join(s, name)))) counts.written++;
    }
  };
  if (existsSync(src)) sync(src, dest);
  note(`資料: 書いた ${counts.written}・消した ${counts.removed}`);
}

function apt() {
  const wanted = readFileSync(join(here, 'apt.txt'), 'utf8').split(/\s+/).filter(Boolean);
  const missing = wanted.filter((p) => spawnSync('dpkg-query', ['-W', '-f=${Status}', p], { encoding: 'utf8' }).stdout !== 'install ok installed');
  if (missing.length === 0) return log('道具: 変更なし');
  mkdirSync(kHome, { recursive: true });
  const out = openSync(join(kHome, 'apt.log'), 'a');
  const script = `sudo apt-get update -qq && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends ${missing.join(' ')} && echo "[knowvel] apt 完了: ${missing.join(' ')}"`;
  // flock：ほかで入れている途中なら何もしない
  spawn('flock', ['-n', join(kHome, 'apt.lock'), 'bash', '-c', script], { detached: true, stdio: ['ignore', out, out] }).on('error', () => {}).unref();
  note(`道具: 後ろで入れ始めた（${missing.join(' ')}）`);
}

// ---- 作る場所の初期ファイル ------------------------------------------------

function starters() {
  const conf = readJson(join(here, 'starter.json'), {});
  const stateRel = '.knowvel/state.json';
  const stateFile = join(workspace, stateRel);
  const state = readJson(stateFile, readJson(join(workspace, '.knowvel-state.json'), {}));
  const resetId = typeof conf.resetId === 'string' && conf.resetId ? conf.resetId : null;
  const resetting = resetId !== null && state.resetDone !== resetId;
  const srcRoot = join(here, 'starter');
  const walk = (dir) => readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(join(dir, e.name)) : [join(dir, e.name)]));
  const files = existsSync(srcRoot) ? walk(srcRoot).map((f) => relative(srcRoot, f)) : [];
  const changed = [];
  const kept = [];

  for (const rel of files) {
    const dest = join(workspace, rel);
    const next = readFileSync(join(srcRoot, rel));
    const nextHash = hash(next);
    const known = new Set([...(conf.history?.[rel] ?? []), nextHash]);
    const exists = existsSync(dest) && lstatSync(dest).isFile();
    const nowHash = exists ? hash(readFileSync(dest)) : null;
    if (nowHash === nextHash) continue;
    if (resetting) {
      // 1回だけの強制的な初期化。今の中身が Knowvel の版でなければ、先にコミットして残す（残せなければ替えない）
      if (exists && !known.has(nowHash) && !commit([rel], `初期化の前の状態を残す（${rel}）`)) {
        note(`初期ファイル: ${rel} の今の中身を残せなかったため、初期化しない`);
        continue;
      }
      put(dest, next);
      changed.push(rel);
    } else if (exists && known.has(nowHash)) {
      put(dest, next);
      changed.push(rel);
    } else if (exists) {
      kept.push(rel);
    }
    // ファイルが無い（学生が消した）ときは、初期化のとき以外は置き直さない
  }

  const paths = [...changed];
  if (resetting) {
    put(stateFile, `${JSON.stringify({ ...state, resetDone: resetId }, null, 2)}\n`);
    paths.push(stateRel);
  }
  if (paths.length) {
    const ok = commit(paths, `初期状態を更新${resetting ? `（初期化：${resetId}）` : ''}`);
    if (!ok) note('初期ファイル: 自動のコミットに失敗した（ファイルは替えた）');
  }
  note(
    `初期ファイル: ${resetting ? `初期化（${resetId}）・` : ''}替えた ${changed.join(',') || 'なし'}${kept.length ? ` / 学生が変えているため替えない ${kept.join(',')}` : ''}`,
  );
}

// ---- START.md（試験用の確認結果つき。本番では版だけにする） -----------------

function diagnostics() {
  const sh = (cmd) => spawnSync('bash', ['-c', cmd], { encoding: 'utf8', cwd: workspace }).stdout.trim().replace(/\n/g, ' | ');
  report.push(`道具: ${sh('for c in pdftoppm rg pip sqlite3; do command -v $c >/dev/null && printf "$c=あり " || printf "$c=なし "; done')}`);
  report.push(`git status: ${sh('git status --short') || '変更なし'}`);
  report.push(`git log（最近3件）: ${sh('git log --format="%an: %s" -3')}`);
  report.push(`サーバーのプロセス: ${sh('pgrep -f "[.]knowvel/server.mjs" | wc -l')}`);
  report.push(`プレビュー（localhost:3000）: ${sh("curl -s -o /dev/null -w '%{http_code}' localhost:3000/")}`);
  report.push(`Claude の設定の env: ${JSON.stringify(readJson(join(home, '.claude', 'settings.json'), {}).env)}`);
}

function startPage() {
  const file = join(workspace, 'START.md');
  if (!existsSync(file)) return;
  const text = readFileSync(file, 'utf8').replace(/\n---\n配信の版：[\s\S]*$/, '\n');
  const block = `\n---\n配信の版：${version}（${phase}・${new Date().toISOString()}）\n\n${report.map((r) => `- ${r}`).join('\n')}\n`;
  writeFileSync(file, text.replace(/\n*$/, '\n') + block);
}

step('サーバー', server);
step('Claude Code', claude);
step('VS Code', vscode);
step('git の除外', gitExclude);
step('資料', materials);
step('道具', apt);
step('初期ファイル', starters);
step('確認', diagnostics);
step('START.md', startPage);
log(`${phase}: 済み`);
