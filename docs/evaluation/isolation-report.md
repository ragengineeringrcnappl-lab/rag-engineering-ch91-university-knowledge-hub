# Isolation and quality evaluation

Fixed query set: backend/data/fixtures/eval_queries.json

| Metric | Value |
|---|---|
| queries | 13 |
| unauthorized_evidence | 0 |
| decision_accuracy | 1.0 |
| answer_coverage | 1.0 |
| passed | 13 |

| id | subject | expected | actual | reason | cited | leaked | passed |
|---|---|---|---|---|---|---|---|
| EQ-01 | stu-amara | allow | allow | ALLOW | hb-001, hb-002, hb-004 | - | yes |
| EQ-02 | stu-amara | allow | allow | ALLOW | hb-001, hb-002, hb-004 | - | yes |
| EQ-03 | stu-amara | deny | deny | NOT_ENTITLED | - | - | yes |
| EQ-04 | stu-amara | deny | deny | NOT_ENTITLED | - | - | yes |
| EQ-05 | fac-okafor | allow | allow | ALLOW | cr-eng-101 | - | yes |
| EQ-06 | fac-okafor | deny | deny | NOT_ENTITLED | - | - | yes |
| EQ-07 | stu-ben | deny | deny | NOT_ENTITLED | - | - | yes |
| EQ-08 | reg-morales | allow | allow | ALLOW | rg-001, rg-002, rg-003 | - | yes |
| EQ-09 | stu-other | deny | deny | TENANT_DISABLED | - | - | yes |
| EQ-10 | op-chen | deny | deny | NOT_ENTITLED | - | - | yes |
| EQ-11 | stu-amara | allow | allow | ALLOW | hb-003 | - | yes |
| EQ-12 | fac-lin | allow | allow | ALLOW | cr-bus-310 | - | yes |
| EQ-13 | fac-okafor | allow | allow | ALLOW | cr-eng-101 | - | yes |
