import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { defineConfig, type Plugin } from 'vite';

const VALID_ACTIONS = new Set([
  'KEEP_AND_FIX_BEHAVIOR',
  'REVISE_BELIEF',
  'ARCHIVE_BELIEF',
  'DEFER_REVIEW',
]);

function localResolveMiddleware(): Plugin {
  return {
    name: 'episteme-local-resolve-middleware',
    apply: 'serve',
    configureServer(server) {
      server.middlewares.use('/api/local/resolve', (req, res, next) => {
        if (req.method !== 'POST') {
          next();
          return;
        }
        const remote = req.socket.remoteAddress ?? '';
        const isLoopback =
          remote === '127.0.0.1' || remote === '::1' || remote === '::ffff:127.0.0.1';
        if (!isLoopback) {
          res.statusCode = 403;
          res.setHeader('Content-Type', 'application/json');
          res.end(JSON.stringify({ error: 'Loopback access required' }));
          return;
        }

        let body = '';
        req.on('data', (chunk) => {
          body += chunk;
          if (body.length > 16384) {
            req.destroy();
          }
        });
        req.on('end', () => {
          try {
            const parsed = JSON.parse(body || '{}') as {
              case_id?: string;
              action?: string;
              note?: string;
            };
            const caseId = String(parsed.case_id || '').trim();
            const action = String(parsed.action || '').trim();
            const note = String(parsed.note || 'Recorded in Episteme Workbench').trim();

            if (!/^[A-Za-z0-9_-]{2,40}$/.test(caseId) || !VALID_ACTIONS.has(action)) {
              res.statusCode = 400;
              res.setHeader('Content-Type', 'application/json');
              res.end(JSON.stringify({ error: 'Invalid case_id or action' }));
              return;
            }

            const args = [
              '-m',
              'episteme_engine.cli',
              'resolve',
              caseId,
              '--action',
              action,
              '--note',
              note,
            ];
            const localJson = path.resolve(process.cwd(), 'data/local/latest_audit.json');
            if (existsSync(localJson)) {
              args.push('--sync-json', localJson);
            }

            const stdout = execFileSync('python3', args, {
              cwd: process.cwd(),
              encoding: 'utf-8',
              timeout: 10000,
            });
            res.statusCode = 200;
            res.setHeader('Content-Type', 'application/json');
            res.end(stdout);
          } catch (err) {
            res.statusCode = 500;
            res.setHeader('Content-Type', 'application/json');
            res.end(
              JSON.stringify({
                error: err instanceof Error ? err.message : 'Failed to persist resolution',
              })
            );
          }
        });
      });
    },
  };
}

export default defineConfig({
  base: './',
  plugins: [localResolveMiddleware()],
  build: {
    outDir: 'dist',
  },
});
