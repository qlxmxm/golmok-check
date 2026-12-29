# S3 화면 배포, HTTPS, 로그인·즐겨찾기 (AWS)

```
Route 53 → CloudFront ┬ 화면        → S3
                      ├ /api/*      → EC2 (Nginx → FastAPI)
                      └ /account/*  → API Gateway → Lambda → DynamoDB
로그인: Cognito 로그인 화면
배포: main push → ci 성공 → front 워크플로가 S3 업로드 (백엔드는 기존 서버 자동 배포)
```

`/account/config` 가 없는 곳(로컬, 지금의 HTTP 주소)에서는 로그인 화면 요소가 나오지 않는다.

## 1. 만들기 (AWS 콘솔의 CloudShell, 시드니 ap-southeast-2)

1. EC2 에 탄력적 IP 를 연결하고 '퍼블릭 IPv4 DNS' 를 복사한다.
2. `infra/account.yaml` 을 CloudShell 에 올리고 실행한다. 처음에는 도메인 없이 만든다.

```
aws cloudformation deploy --stack-name golmok --template-file account.yaml \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides Ec2DnsName=<퍼블릭 DNS> DomainPrefix=<겹치지 않는 이름>
```

GitHub OIDC 제공자가 이미 있다는 오류가 나면 `CreateOidcProvider=false` 를 덧붙인다.

3. 값 확인: `aws cloudformation describe-stacks --stack-name golmok --query "Stacks[0].Outputs"`

## 2. GitHub 저장소 변수 (Settings → Secrets and variables → Actions → Variables)

| 이름 | 값 |
|---|---|
| `AWS_ROLE_ARN` | DeployRoleArn |
| `FRONT_BUCKET` | FrontBucket |
| `DISTRIBUTION_ID` | DistributionId |

비밀 키는 저장하지 않는다. 변수를 넣은 뒤의 `main` push 부터 화면이 올라간다.
그 전에는 S3 가 비어 있어 CloudFront 주소의 화면이 열리지 않는다.

## 3. 도메인 (선택)

1. 도메인을 준비하고 Route 53 호스팅 영역을 만든다.
2. **버지니아(us-east-1)** 의 ACM 에서 그 도메인의 인증서를 DNS 검증으로 발급한다.
3. 1번 명령에 `DomainName=... HostedZoneId=... CertificateArn=...` 를 덧붙여 다시 실행한다.

## 비용과 정리

- Route 53 호스팅 영역은 월 요금이 있고, 도메인 등록비는 따로다. 자동 갱신을 끈다.
- 끝나면 스택을 삭제한다(S3 는 먼저 비워야 한다). DynamoDB 테이블과 Cognito 사용자 풀은 남으므로 직접 지운다.

## 남은 일

- CloudFront 를 거치면 Nginx 의 IP 당 요청 제한이 CloudFront IP 기준이 된다. 보안 그룹 80 을 CloudFront 접두사 목록으로 좁힌 뒤 실제 IP 를 읽도록 설정해야 한다.
- EC2 와 CloudFront 사이는 HTTP 다.
