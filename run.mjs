// Knowvel が配るものを、学生の Codespace に反映する（テンプレートの .devcontainer/knowvel.mjs から呼ばれる）。
// 何度実行しても同じ結果になるように書く。学生が作ったファイルは、消さない・上書きしない。
//
//   start  … 起動のたび（postStartCommand）
//   attach … 接続のたび（postAttachCommand）
import { createHash } from 'node:crypto';
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync, openSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

// 入口（knowvel.mjs）が新しい版を使ってよいかを確かめるときに呼ぶ。import が通れば、何もせずに終わる。
if (process.argv[2] === 'selftest') process.exit(0);

const here = dirname(fileURLToPath(import.meta.url));
const home = homedir();
const workspace = process.env.KNOWVEL_WORKSPACE ?? process.cwd();
const kHome = process.env.KNOWVEL_HOME ?? join(home, '.knowvel');
const phase = process.argv[2] ?? 'start';
const version = readFileSync(join(here, 'VERSION'), 'utf8').trim();
const log = (msg) => console.log(`[knowvel ${version}] ${msg}`);

const hash = (buf) => createHash('sha256').update(buf).digest('hex');
const readJson = (file, fallback) => {
  try {
    return JSON.parse(readFileSync(file, 'utf8'));
  } catch {
    return fallback;
  }
};
/** 中身が違うときだけ書く（同じなら触らない。--watch の再起動を無駄に起こさない） */
function put(file, content) {
  mkdirSync(dirname(file), { recursive: true });
  if (existsSync(file) && readFileSync(file).equals(Buffer.from(content))) return false;
  writeFileSync(file, content);
  return true;
}
function step(name, fn) {
  try {
    fn();
  } catch (error) {
    log(`${name}: 失敗（続ける）: ${error.message}`);
  }
}

// 1. プレビューのサーバー
function server() {
  const changed = put(join(kHome, 'bin', 'server.mjs'), readFileSync(join(here, 'server.mjs')));
  log(`サーバー: ${changed ? '更新した' : '変更なし'}`);
}

// 2. Claude Code の設定（リポジトリの外。学生のファイルには入らない）
//    env と permissions.deny は、前回 Knowvel が入れたもの（~/.knowvel/claude-managed.json）を覚えておき、
//    配らなくなったものは消す。学生や Claude Code が足したものは触らない。
function claude() {
  put(join(home, '.claude', 'CLAUDE.md'), readFileSync(join(here, 'claude', 'CLAUDE.md')));
  const file = join(home, '.claude', 'settings.json');
  const managedFile = join(kHome, 'claude-managed.json');
  const ours = readJson(join(here, 'claude', 'settings.json'), {});
  const before = readJson(managedFile, { env: [], deny: [], keys: [] });
  // 試験用の移行：記録を書く前の版（v4）が入れた試験用の env を、配らなくなったものとして扱う
  if (!existsSync(managedFile)) before.env = ['KNOWVEL_TRIAL', 'ANTHROPIC_BASE_URL', 'ANTHROPIC_AUTH_TOKEN'];
  const settings = readJson(file, {});
  const env = { ...settings.env };
  for (const key of before.env) if (!(key in (ours.env ?? {}))) delete env[key];
  Object.assign(env, ours.env);
  settings.env = env;
  const oursDeny = ours.permissions?.deny ?? [];
  const deny = (settings.permissions?.deny ?? []).filter((d) => oursDeny.includes(d) || !before.deny.includes(d));
  settings.permissions = { ...settings.permissions, deny: [...new Set([...deny, ...oursDeny])] };
  const keys = Object.keys(ours).filter((k) => k !== 'env' && k !== 'permissions');
  for (const key of before.keys) if (!keys.includes(key)) delete settings[key];
  for (const key of keys) settings[key] = ours[key];
  const changed = put(file, JSON.stringify(settings, null, 2) + '\n');
  put(managedFile, JSON.stringify({ env: Object.keys(ours.env ?? {}), deny: oursDeny, keys }, null, 2) + '\n');
  log(`Claude Code の設定: ${changed ? '更新した' : '変更なし'}`);
}

// 3. VS Code の設定。作る場所の .vscode/settings.json（ワークスペースの設定）に足す。
//    Codespace の中の設定（~/.vscode-remote/data/Machine/settings.json）には書かない。
//    先に作ると、devcontainer.json の customizations の設定が書き込まれなくなるため（11/29 の試験で確認）。
function vscode() {
  const file = join(workspace, '.vscode', 'settings.json');
  const ours = readJson(join(here, 'vscode-settings.json'), {});
  const settings = readJson(file, {});
  for (const [key, value] of Object.entries(ours)) {
    settings[key] = value && typeof value === 'object' && !Array.isArray(value) ? { ...settings[key], ...value } : value;
  }
  const changed = put(file, JSON.stringify(settings, null, 2) + '\n');
  log(`VS Code の設定: ${changed ? '更新した' : '変更なし'}`);
}

// 4. 道具（apt）。足りないものだけを、起動を止めないように後ろで入れる
function apt() {
  const wanted = readFileSync(join(here, 'apt.txt'), 'utf8').split(/\s+/).filter(Boolean);
  const missing = wanted.filter((p) => spawnSync('dpkg-query', ['-W', '-f=${Status}', p], { encoding: 'utf8' }).stdout !== 'install ok installed');
  if (missing.length === 0) {
    report.push('apt: 足りないものなし（入れていない）');
    return log('道具: 変更なし');
  }
  report.push(`apt: 足りないので入れ始めた（${missing.join(' ')}）`);
  const out = openSync(join(kHome, 'apt.log'), 'a');
  const script = `sudo apt-get update -qq && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends ${missing.join(' ')} && echo "[knowvel] apt 完了: ${missing.join(' ')}"`;
  // flock：ほかで入れている途中なら何もしない（止まった Codespace で鍵が残っても、プロセスが無ければ外れる）
  spawn('flock', ['-n', join(kHome, 'apt.lock'), 'bash', '-c', script], { detached: true, stdio: ['ignore', out, out] }).on('error', () => {}).unref();
  log(`道具: 後ろで入れ始めた（${missing.join(' ')}）。記録は ${join(kHome, 'apt.log')}`);
}

// 5. 教材（作る場所の 資料/ に置く）。
//    無ければ置く。置いたあと学生が変えていなければ新しい版に替える。学生が変えた・消したものは触らない。
//    何を置いたかは .git/knowvel/delivered.json に記録する。作る場所の中なのでリビルドしても残り、
//    .git の中なのでコミットされず、一覧にも出ない。.devcontainer の中に置くと「リビルドしますか」が出る（11/29 の試験）。
function materials() {
  const src = join(here, 'materials');
  const record = join(workspace, '.git', 'knowvel', 'delivered.json');
  const oldRecord = join(workspace, '.devcontainer', '.knowvel-delivered.json');
  const delivered = readJson(record, readJson(oldRecord, {}));
  if (existsSync(oldRecord)) rmSync(oldRecord);
  const walk = (dir) => readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(join(dir, e.name)) : [join(dir, e.name)]));
  const results = { placed: [], updated: [], kept: [] };
  for (const file of existsSync(src) ? walk(src) : []) {
    const rel = relative(src, file);
    const dest = join(workspace, '資料', rel);
    const content = readFileSync(file);
    const newHash = hash(content);
    if (!existsSync(dest)) {
      if (delivered[rel]) { results.kept.push(`${rel}（消されている）`); continue; }
      put(dest, content);
      delivered[rel] = newHash;
      results.placed.push(rel);
      continue;
    }
    const nowHash = hash(readFileSync(dest));
    if (nowHash === newHash) { delivered[rel] = newHash; continue; }
    if (delivered[rel] === nowHash) {
      put(dest, content);
      delivered[rel] = newHash;
      results.updated.push(rel);
    } else {
      results.kept.push(`${rel}（学生が変えている）`);
    }
  }
  put(record, JSON.stringify(delivered, null, 2) + '\n');
  report.push(`教材: 置いた ${results.placed.join(',') || 'なし'} / 更新 ${results.updated.join(',') || 'なし'} / そのまま ${results.kept.join(',') || 'なし'}`);
  log(`教材: 置いた ${results.placed.length}・更新 ${results.updated.length}・そのまま ${results.kept.length} ${results.kept.join(' ')}`);
}

// 6. START.md に配信の版と、試験用の確認結果を書く（本番では版だけにする）
const report = [];
function diagnostics() {
  const sh = (cmd) => spawnSync('bash', ['-c', cmd], { encoding: 'utf8', cwd: workspace }).stdout.trim().replace(/\n/g, ' | ');
  const machine = readJson(join(home, '.vscode-remote', 'data', 'Machine', 'settings.json'), null);
  report.push(`Machine の設定のキー: ${machine ? Object.keys(machine).join(', ') : '（ファイルなし）'}`);
  report.push(`道具: ${sh('for c in pdftoppm rg pip sqlite3; do command -v $c >/dev/null && printf "$c=あり " || printf "$c=なし "; done')}`);
  report.push(`git status: ${sh('git status --short') || '変更なし'}`);
  report.push(`サーバーのプロセス: ${sh('pgrep -f "[b]in/server.mjs" | wc -l')}`);
  report.push(`Claude の設定の env: ${JSON.stringify(readJson(join(home, '.claude', 'settings.json'), {}).env)}`);
  report.push(`プレビュー（localhost:3000）: ${sh("curl -s -o /dev/null -w '%{http_code}' localhost:3000/")}`);
  report.push(`コンテナの起動時刻: ${sh('ps -o lstart= -p 1')}`);
  report.push(`記録: ${existsSync(join(workspace, '.git', 'knowvel', 'delivered.json')) ? '.git/knowvel にある' : 'なし'} / 古い記録: ${existsSync(join(workspace, '.devcontainer', '.knowvel-delivered.json')) ? 'ある' : 'なし'}`);
}
function startPage() {
  const file = join(workspace, 'START.md');
  if (!existsSync(file)) return;
  const text = readFileSync(file, 'utf8').replace(/\n---\n配信の版：[\s\S]*$/, '\n');
  const block = `\n---\n配信の版：${version}（${phase}・${new Date().toISOString()}）\n\n${report.map((r) => `- ${r}`).join('\n')}\n`;
  writeFileSync(file, text.replace(/\n*$/, '\n') + block);
}

// 起動のたびと接続のたびに、同じことをする（どれも、変わっていなければ何もしない）
step('サーバー', server);
step('Claude Code', claude);
step('VS Code', vscode);
step('道具', apt);
step('教材', materials);
step('確認', diagnostics);
step('START.md', startPage);
log(`${phase}: 済み`);
