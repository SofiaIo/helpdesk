import http from 'k6/http';
import exec from 'k6/execution';
import { Counter, Rate, Trend } from 'k6/metrics';

const base = __ENV.BASE_URL || 'http://app:8000';
const mode = __ENV.MODE || 'mixed';
const rate = Number(__ENV.RATE || 1);
const seconds = Number(__ENV.SECONDS || 30);
const targets = JSON.parse(open(__ENV.TARGETS || './results/targets.json'));
if (!['mixed', 'heavy'].includes(mode) || !Number.isInteger(rate) || rate < 1 ||
    !Number.isInteger(seconds) || seconds < 10) {
    throw new Error('Use MODE=mixed or heavy, positive integer RATE and SECONDS >= 10');
}

const duration = new Trend('load_duration', true);
const failed = new Rate('load_failed');
const started = new Counter('load_started');
const completed = new Counter('load_completed');
const rejected = new Counter('load_rejected');
const dbTime = new Trend('load_db_ms', true);
const serverTime = new Trend('load_server_ms', true);
const queries = new Trend('load_db_queries');

const maxVUs = Number(__ENV.MAX_VUS || Math.max(40, Math.min(256, rate * 8)));
export const options = {
    scenarios: {
        requests: {
            executor: 'constant-arrival-rate',
            rate,
            timeUnit: '1s',
            duration: seconds + 's',
            preAllocatedVUs: Math.min(maxVUs, Math.max(10, rate * 3)),
            maxVUs,
            gracefulStop: '35s',
        },
    },
    thresholds: {
        load_duration: ['p(95)<500'],
        load_failed: ['rate<0.01'],
    },
    summaryTrendStats: ['min', 'med', 'p(95)', 'max', 'avg'],
    systemTags: ['status', 'method', 'name', 'scenario', 'expected_response', 'error_code'],
};

export function setup() {
    const response = http.post(base + '/api/login',
        JSON.stringify({ login: 'demo', password: 'demo' }),
        { headers: { 'Content-Type': 'application/json' }, tags: { phase: 'setup' } });
    if (response.status !== 200 || !response.cookies.session) {
        throw new Error('Login failed: HTTP ' + response.status);
    }
    if (mode === 'mixed' && (!targets.comments.length || !targets.status.length)) {
        throw new Error('Empty write target lists; seed work first');
    }
    return { session: response.cookies.session[0].value };
}

export function operationFor(i) {
    if (mode === 'heavy') return 'summary';
    const n = (i * 37 + 11) % 100;
    if (n < 5) return 'me';
    if (n < 10) return 'categories';
    if (n < 30) return 'list';
    if (n < 40) return 'filtered_list';
    if (n < 70) return 'card';
    if (n < 80) return 'create';
    if (n < 92) return 'comment';
    if (n < 99) return 'status';
    return 'summary';
}

export default function (data) {
    const i = exec.scenario.iterationInTest;
    const op = operationFor(i);
    let path = '', method = 'GET', body = null, expected = [200];
    switch (op) {
        case 'me': path = '/api/me'; break;
        case 'categories': path = '/api/categories'; break;
        case 'list': path = '/api/tickets?page=1&size=20'; break;
        case 'filtered_list': path = '/api/tickets?page=1&size=20&status=in_progress&category_id=2'; break;
        case 'card': path = '/api/tickets/150'; break;
        case 'summary': path = '/api/summary'; break;
        case 'create':
            path = '/api/tickets'; method = 'POST'; expected = [201];
            body = { title: 'Нагрузочный тест ' + i, body: 'Проверка регистрации заявки', category_id: 1 };
            break;
        case 'comment':
            path = '/api/tickets/' + targets.comments[i % targets.comments.length] + '/comments';
            method = 'POST'; expected = [201, 409]; body = { body: 'Комментарий нагрузочного теста' };
            break;
        case 'status':
            path = '/api/tickets/' + targets.status[i % targets.status.length] + '/status';
            method = 'PATCH'; expected = [200, 409]; body = { status: 'closed' };
            break;
    }
    const tags = { op, name: op, phase: 'load' };
    started.add(1, tags);
    http.setResponseCallback(http.expectedStatuses(...expected));
    const r = http.request(method, base + path, body === null ? null : JSON.stringify(body), {
        headers: { 'Content-Type': 'application/json' },
        cookies: { session: { value: data.session, replace: true } },
        tags,
        timeout: '30s',
    });
    const resultTags = { ...tags, http_status: String(r.status) };
    const ok = expected.includes(r.status);
    duration.add(r.timings.duration, resultTags);
    completed.add(1, resultTags);
    failed.add(!ok, resultTags);
    if (r.status === 409 && ok) rejected.add(1, resultTags);
    const timing = r.headers['Server-Timing'];
    if (timing) {
        const db = /db;dur=([0-9.]+)/.exec(timing);
        const total = /total;dur=([0-9.]+)/.exec(timing);
        const count = r.headers['X-Db-Queries'] || r.headers['X-DB-Queries'];
        if (db && total && count !== undefined && ok) {
            dbTime.add(Number(db[1]), resultTags);
            serverTime.add(Number(total[1]), resultTags);
            queries.add(Number(count), resultTags);
        }
    }
    if (!ok) console.error(JSON.stringify({
        op, method, path, status: r.status, error: r.error,
        body: String(r.body || '').slice(0, 250)
    }));
}
