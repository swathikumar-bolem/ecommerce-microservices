
pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
        skipDefaultCheckout(true)
        timeout(time: 30, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '5'))
    }

    environment {
        JDK17 = '/usr/lib/jvm/java-17-amazon-corretto.x86_64'
        JDK21 = '/usr/lib/jvm/java-21-amazon-corretto.x86_64'

        MAVEN_OPTS = '-Xms256m -Xmx1024m'

        IMAGE_REPO = 'kumarbolem/product-service'
        SONAR_HOST_URL = 'http://127.0.0.1:9000'
    }

    stages {

        stage('Checkout') {
            steps {
                deleteDir()
                checkout scm

                script {
                    env.SHORT_SHA = sh(
                        script: 'git rev-parse --short=12 HEAD',
                        returnStdout: true
                    ).trim()

                    env.IMAGE_TAG = "ci-${env.SHORT_SHA}-${env.BUILD_NUMBER}"

                    env.IMAGE_REF = "${env.IMAGE_REPO}:${env.IMAGE_TAG}"
                }

                echo "Release image: ${env.IMAGE_REF}"
            }
        }

        stage('Maven Build and Unit Tests') {
            steps {
                dir('product-service') {
                    withEnv([
                        "JAVA_HOME=${env.JDK17}",
                        "PATH+JAVA=${env.JDK17}/bin"
                    ]) {
                        sh '''
                            java -version
                            mvn -version

                            mvn -B clean verify \
                              -DfailIfNoTests=true
                        '''
                    }
                }
            }

            post {
                always {
                    junit(
                        testResults: 'product-service/target/surefire-reports/TEST-*.xml',
                        allowEmptyResults: true
                    )
                }
            }
        }

        stage('Verify Code Coverage') {
            steps {
                sh '''
                    test -s product-service/target/site/jacoco/jacoco.xml
                    test -s product-service/target/product-service-1.0.0.jar

                    echo "JaCoCo report and JAR verified"
                '''

                archiveArtifacts(
                    artifacts: 'product-service/target/product-service-1.0.0.jar,product-service/target/site/jacoco/**',
                    fingerprint: true
                )
            }
        }

        stage('SonarQube Quality Gate') {
            steps {
                dir('product-service') {
                    withEnv([
                        "JAVA_HOME=${env.JDK21}",
                        "PATH+JAVA=${env.JDK21}/bin",
                        'SONAR_SCANNER_JAVA_OPTS=-Xmx1024m'
                    ]) {
                        withCredentials([
                            string(
                                credentialsId: 'sonarqube-token',
                                variable: 'SONAR_TOKEN'
                            )
                        ]) {
                            sh '''
                                set +x
                                mvn -version

                                mvn -B \
                                  org.sonarsource.scanner.maven:sonar-maven-plugin:5.5.0.6356:sonar \
                                  -Dsonar.projectKey=ecommerce-product-service \
                                  -Dsonar.java.jdkHome="$JDK17" \
                                  -Dsonar.scanner.skipJreProvisioning=true \
                                  -Dsonar.coverage.jacoco.xmlReportPaths=target/site/jacoco/jacoco.xml \
                                  -Dsonar.qualitygate.wait=true \
                                  -Dsonar.qualitygate.timeout=300
                            '''
                        }
                    }
                }
            }
        }

        stage('Docker Image Build') {
            steps {
                sh '''
                    docker build --pull \
                      -f product-service/Dockerfile.ci \
                      --label "org.opencontainers.image.revision=$(git rev-parse HEAD)" \
                      -t "$IMAGE_REF" \
                      product-service/
                '''
            }
        }

        stage('Trivy Security Gate') {
            steps {
                sh '''
                    SCAN_EXIT=0

                    trivy image \
                      --scanners vuln \
                      --severity HIGH,CRITICAL \
                      --exit-code 1 \
                      --timeout 10m \
                      --format table \
                      --output trivy-report.txt \
                      "$IMAGE_REF" || SCAN_EXIT=$?

                    if [ -f trivy-report.txt ]; then
                        cat trivy-report.txt
                    fi

                    exit "$SCAN_EXIT"
                '''
            }
        }

        stage('Docker Hub Push') {
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: 'dockerhub-creds',
                        usernameVariable: 'DOCKER_USER',
                        passwordVariable: 'DOCKER_TOKEN'
                    )
                ]) {
                    sh '''#!/bin/bash
set -euo pipefail
set +x

export DOCKER_CONFIG="$(mktemp -d)"
trap 'rm -rf "$DOCKER_CONFIG"' EXIT

printf '%s' "$DOCKER_TOKEN" | \
  docker login \
    --username "$DOCKER_USER" \
    --password-stdin

if ! docker push "$IMAGE_REF" > docker-push.log 2>&1; then
    cat docker-push.log
    exit 1
fi

cat docker-push.log

DIGEST=$(awk '/digest: sha256:/ {
    for (i=1; i<=NF; i++)
        if ($i=="digest:") print $(i+1)
}' docker-push.log | tail -1)

echo "$DIGEST" | grep -Eq '^sha256:[0-9a-f]{64}$'

echo "$IMAGE_REPO@$DIGEST" > release-image.txt
git rev-parse HEAD > release-commit.txt
'''
                }
            }
        }

        stage('Release Metadata') {
            steps {
                sh '''
                    echo "Published image tag:"
                    echo "$IMAGE_REF"

                    echo "Immutable image reference:"
                    cat release-image.txt
                '''

                archiveArtifacts(
                    artifacts: 'release-image.txt,release-commit.txt',
                    fingerprint: true
                )
            }
        }
    }

    post {
        always {
            archiveArtifacts(
                artifacts: 'trivy-report.txt,docker-push.log',
                allowEmptyArchive: true
            )
        }

        success {
            echo 'CI PASSED: Image published and digest recorded.'
        }

        failure {
            echo 'CI FAILED: Investigate the failed stage before promotion.'
        }
    }
}

