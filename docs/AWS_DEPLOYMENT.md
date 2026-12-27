# AWS deployment guide

The quick route below has been deployed on EC2 with S3, Bedrock and CloudWatch in us-east-1. The RDS, KMS and custom-domain routes are prepared but have not been deployed. Try each step in a test account first. Replace every `REPLACE_...` value in `deploy/aws/`.

**Quick route for one EC2 server:** `deploy/aws/ec2/build-package.sh` creates `VendorShield-EC2.zip`. Upload it to an Ubuntu 24.04 instance that has the IAM role, unzip it, and run `sudo bash vendorshield-ec2/setup.sh YOUR_BUCKET_NAME`. It installs everything, uses SQLite and a self-signed certificate, and then checks S3, Bedrock and the IAM limits. Defaults are us-east-1 and Nova 2 Lite; override them with `REGION` and `MODEL`. The sections below explain each part and the RDS route.

| Need | Service | Prepared in this project |
|---|---|---|
| Hosting | EC2 | `vendorshield.service`, `nginx.conf` |
| Documents and reports | S3 | `app/storage/s3.py`, `bucket-policy.json` |
| Permissions | IAM role | `app-role-policy.json`, `ec2-trust-policy.json` |
| Analysis | Bedrock | `app/ai/bedrock.py` |
| Monitoring | CloudWatch | `cloudwatch-agent.json` |
| API activity | CloudTrail | Turned on in your account, no code needed |
| Database | RDS for PostgreSQL (recommended) | The same migrations as SQLite |

## 1. S3

1. Create a bucket in your Region. Keep **Block Public Access** on, and turn on versioning.
2. Attach `bucket-policy.json`, which refuses connections without HTTPS.
3. The app encrypts each object with SSE-S3. To use your own KMS key, set `S3_KMS_KEY_ID`, and give the role `kms:GenerateDataKey` and `kms:Decrypt` on that key.

The bucket needs no CORS rules: browsers never talk to S3 directly.

## 2. Bedrock

1. In your Region, choose a text model that supports the **Converse API with tool use**, including a forced tool choice. Check that your account has access to it.
2. Put its ID in `BEDROCK_MODEL_ID`. Some models can only be called through an inference profile. In that case use the profile ID, and in `app-role-policy.json` allow both the profile ARN and the ARN of the underlying model in every Region the profile covers.
3. Run one assessment with test documents, and compare the results with your own reading before you rely on them.

Vendor answers and document text are sent to the model. Check that this fits your agreements with vendors.

If a call fails, the assessment keeps its state and the analyst sees the reason. The code is in the analysis history:

| Code | Likely cause |
|---|---|
| `ai_access_denied` | The role lacks `bedrock:InvokeModel`, or the account has no access to the model |
| `ai_model_not_found` | Wrong model ID or Region |
| `ai_request_rejected` | The model does not support forced tool use, or the input is too long. Lower `AI_MAX_INPUT_CHARS` |
| `ai_throttled` | Quota reached |
| `ai_timeout` | Raise `BEDROCK_READ_TIMEOUT`, and `proxy_read_timeout` in nginx |
| `ai_output_truncated` | Raise `BEDROCK_MAX_TOKENS` |

## 3. IAM

1. Create a role with `ec2-trust-policy.json` and attach `app-role-policy.json`.
2. Attach the AWS managed policy `CloudWatchAgentServerPolicy` if you use the CloudWatch agent.
3. Attach the role to the instance as an instance profile.

Do not create access keys. boto3 finds the role's temporary credentials by itself, and the app has no setting for keys.

## 4. Database

Create an RDS PostgreSQL instance in private subnets, with encryption on. Allow port 5432 only from the instance's security group. The supplied `DATABASE_URL` example uses `sslmode=require`. SQLite also works on a single instance, but then backups are up to you.

## 5. EC2

1. Launch a Linux instance with Python 3.10 or later. Require **IMDSv2**. Open ports 80 and 443 only, and use Session Manager instead of SSH.
2. Install the application:

   ```bash
   sudo useradd --system --home /opt/vendorshield vendorshield
   # copy the project to /opt/vendorshield, then:
   cd /opt/vendorshield/backend
   sudo python3 -m venv .venv
   sudo .venv/bin/pip install -r requirements.txt
   sudo mkdir -p data && sudo chown vendorshield data
   ```
3. Save `production.env.example` as `/etc/vendorshield.env`, fill it in, and run `sudo chmod 600 /etc/vendorshield.env`. AWS Secrets Manager or Parameter Store is a better home for the secret key and database password.
4. Create the tables and the first admin:

   ```bash
   sudo bash -c 'set -a; . /etc/vendorshield.env; set +a; cd /opt/vendorshield/backend; .venv/bin/python -m scripts.init_db; .venv/bin/python -m scripts.create_admin'
   ```

   Put values that contain `&`, `$` or spaces in single quotes in the file.
5. Copy `vendorshield.service` to `/etc/systemd/system/`, then run `sudo systemctl enable --now vendorshield`.

## 6. Frontend and HTTPS

1. Build with `npm ci && npm run build`, and copy `frontend/dist` to `/var/www/vendorshield`.
2. Get a certificate for your domain, for example with certbot, and install `nginx.conf` with your domain name.
3. Set `CORS_ORIGINS` to exactly your HTTPS address. Sign-in is refused from other addresses.

The frontend and API must share one address, because the session cookie is SameSite=Strict.

## 7. Monitoring

- Install the CloudWatch agent with `cloudwatch-agent.json`. Add alarms for 5xx responses, disk use, and bursts of 401 and 403 responses.
- Turn on a CloudTrail trail for management events. Add S3 data events for the bucket to record each object access.
- `GET /api/v1/health` checks the app and its database.

## Before going live

- [ ] Read *Known limits* in [SECURITY.md](SECURITY.md)
- [ ] `ENVIRONMENT=production`, a new `SECRET_KEY`, `COOKIE_SECURE=true`. The app refuses to start otherwise
- [ ] No demo data in the database
- [ ] Backups turned on, and one restore tested
- [ ] A shared rate limiter, if you run more than one backend process
