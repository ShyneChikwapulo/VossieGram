# Load testing

`seed_load` creates the data (2,000 users, 20,000 articles, 100,000 votes, 30,000 comments). `baseline.js` loads one page at a time with 10 requests in flight, `run.sh <label>` repeats it three times, and `profile.py` times a single visit to each page.

## Discussion pagination

The busiest article has about 1,300 comments, and the page used to render all of them.

| | Before | After |
| --- | --- | --- |
| One visit, response time | 2,510 ms | 71 ms |
| Page size | 4,194 KB | 111 KB |
| 10 concurrent requests | none completed within 60 s | all succeeded, in three runs |

## Before and after on a GitHub Actions runner

The `Load test` workflow ran the old code (`1cfc099`) and the paginated code alternately, three times each, against the same seeded data. Figures are the middle run for the busy discussion with 10 requests in flight.

| | Before | After |
| --- | --- | --- |
| Median | 6.93 s | 321 ms |
| p95 | 7.36 s | 408 ms |
| Requests in the 30 s test | 50 | 932 |

The five unchanged pages had medians within about 4% of each other, and no request failed. The raw exports are in `results/ci/`. This is a single shared runner with synthetic data, so it compares two versions and does not predict production performance.

## Limits of the laptop numbers

They come from one Intel MacBook that runs the load generator and the app together. Across three runs of the same code, median latency rose two to three times on most pages, and in the third run the leaderboards took over 40 s. So these runs do not support a latency or throughput figure under load, and they say nothing about performance in a deployment. All the raw results are in `results/`.
