# The Courtside stats API as a container image (Lab 4 builds it with CodeBuild; Docker is not needed locally).
# Base image from the ECR Public mirror of Docker Official Images, so CodeBuild is not rate-limited by Docker Hub.
FROM public.ecr.aws/docker/library/python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    COMPUTE=fargate

# boto3 is only used when SCORES_TABLE is set; installing it keeps the image ready for that.
RUN pip install --no-cache-dir "boto3>=1.40,<2" \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin courtside

WORKDIR /app
COPY app.py server.py lambda_handler.py season.json ./

# Never run as root: if the process is compromised, it cannot change the image's files.
USER 10001
EXPOSE 8080

CMD ["python", "server.py"]
