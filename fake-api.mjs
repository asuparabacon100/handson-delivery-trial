// 試験用：Claude Code が送る要求を受けて記録するだけの、偽の API（http://127.0.0.1:4100）。
// Claude Code の設定（~/.claude/settings.json の env）で ANTHROPIC_BASE_URL をここに向け、
// 1. env が拡張のパネルに効くか（ここに要求が届くか）
// 2. ~/.claude/CLAUDE.md が読まれるか（要求の中に目印の文字があるか）
// を確かめる。キーの値は記録しない（有無だけ）。
import { appendFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { homedir } from 'node:os';
import { join } from 'node:path';

const logFile = join(homedir(), '.knowvel', 'fake-api.log');
createServer((req, res) => {
  let body = '';
  req.on('data', (c) => (body += c));
  req.on('end', () => {
    let model = null;
    try {
      model = JSON.parse(body).model ?? null;
    } catch {}
    const entry = {
      time: new Date().toISOString(),
      method: req.method,
      url: req.url,
      model,
      authHeader: Boolean(req.headers.authorization || req.headers['x-api-key']),
      claudeMdMarker: (body.match(/KNOWVEL-TRIAL-V\d+/) ?? [null])[0],
      bytes: body.length,
    };
    appendFileSync(logFile, JSON.stringify(entry) + '\n');
    res.writeHead(400, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ type: 'error', error: { type: 'invalid_request_error', message: '試験用の偽のAPIです（Knowvel の配信の試験）' } }));
  });
}).listen(4100, '127.0.0.1');
