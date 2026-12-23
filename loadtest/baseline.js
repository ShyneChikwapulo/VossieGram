// Read latency for the main pages, one page at a time. Needs the seed_load data.
import http from 'k6/http';
import { check, fail } from 'k6';

const BASE = __ENV.BASE_URL || 'http://localhost:8000';
const USERS = 10;
const SECONDS = Number(__ENV.SECONDS || 30);
// Time for slow requests to finish before the next page starts.
const DRAIN = Number(__ENV.DRAIN || 60);
const PAGES = {
  home_hot: '/',
  home_new: '/?sort=new',
  home_topic: '/?topic=python',
  discussion: `/news/${__ENV.ARTICLE_ID}/`,
  leaderboard_week: '/leaderboard/?period=week',
  leaderboard_all: '/leaderboard/?period=all',
};

export const options = {
  scenarios: {},
  thresholds: { checks: ['rate==1'] },
  summaryTrendStats: ['med', 'p(95)', 'p(99)', 'max'],
};

Object.keys(PAGES).forEach((page, index) => {
  options.scenarios[page] = {
    executor: 'constant-vus', vus: USERS, duration: `${SECONDS}s`,
    startTime: `${index * (SECONDS + DRAIN + 5)}s`, gracefulStop: `${DRAIN}s`,
    env: { PAGE: page },
  };
  // Listing a threshold per page makes k6 report that page's figures separately.
  options.thresholds[`http_req_duration{page:${page}}`] = ['max>=0'];
  options.thresholds[`http_reqs{page:${page}}`] = ['count>0'];
});

export function setup() {
  if (!__ENV.ARTICLE_ID) fail('Pass -e ARTICLE_ID=<id of the busy article>');
  const sessions = [];
  for (let number = 1; number <= USERS; number += 1) {
    http.cookieJar().clear(BASE);
    const form = http.get(`${BASE}/login-or-register`);
    const response = http.post(`${BASE}/login-or-register`, {
      csrfmiddlewaretoken: form.cookies.csrftoken[0].value,
      username: `load_${String(number).padStart(6, '0')}`,
      password: __ENV.PASSWORD || 'vossiegram-load',
      signin: '1',
    }, { redirects: 0 });
    if (response.status !== 302) fail(`Sign-in failed with status ${response.status}`);
    sessions.push(response.cookies.sessionid[0].value);
  }
  return { sessions };
}

export default function (data) {
  const response = http.get(`${BASE}${PAGES[__ENV.PAGE]}`, {
    cookies: { sessionid: data.sessions[(__VU - 1) % USERS] },
    redirects: 0,
    tags: { page: __ENV.PAGE },
  });
  check(response, { 'status is 200': (r) => r.status === 200 });
}
