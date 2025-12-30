pipeline {
    agent any

    options {
        skipDefaultCheckout(true)
    }

    environment {
        LOGIN_CREDS = credentials('nexus_credentials')
        IMAGE_TAG = "nexus.toucanint.com/superstream/mab_explainability"
        SONARQUBE_ENV = 'sonar'
    }

    stages {

        stage('Fetch code') {
            steps {
                cleanWs()
                git branch: 'mab_explainability', credentialsId: 'gitea_acc', url: 'https://192.168.61.88:3000/Toucan_Payments_India/superstream_ai.git'
            }
        }

        stage('Login to Nexus registry') {
            steps {
                sh "docker login -u '$LOGIN_CREDS_USR' -p '$LOGIN_CREDS_PSW' nexus.toucanint.com"
            }
        }

        stage('Run Pytest with Coverage in Docker') {
            steps {
                dir('mab_api') {
                    sh '''
                        docker run --rm -v $(pwd):/app -w /app python:3.10.12 bash -c "
                            export PYTHONPATH=/app &&
                            pip install --upgrade pip &&
                            pip install --no-cache-dir -r requirements.txt &&
                            pytest tests --continue-on-collection-errors --cov=. --cov-report=xml || true
                        "
                    '''
                }
            }
        }

        stage('Build & Push Docker Image') {
            steps {
                dir('mab_api') {
                    sh '''
                        docker build -t ${IMAGE_TAG}:${BUILD_NUMBER} .
                        docker push ${IMAGE_TAG}:${BUILD_NUMBER}
                        docker rmi -f ${IMAGE_TAG}:${BUILD_NUMBER} || true
                    '''
                }
            }
        }

        stage('Update image tags in YAMLs') {
            steps {
                dir('mab_api') {
                    sh '''
                        sed -i "s|mab_explainability:tag|mab_explainability:${BUILD_NUMBER}|g" mab.yaml
                        sed -i "s|mab_explainability:tag|mab_explainability:${BUILD_NUMBER}|g" mab-updater.yaml
                    '''
                }
            }
        }

        stage('Deploy to Kubernetes') {
            steps {
                dir('mab_api') {
                    withCredentials([file(credentialsId: 'kube-cluster-super', variable: 'KUBECONFIG')]) {
                        sh '''
                            kubectl apply -f mab-updater.yaml
                            kubectl apply -f mab.yaml
                        '''
                    }
                }
            }
        }

        // stage('SonarQube Scan') {
        //     steps {
        //         script {
        //             def scannerHome = tool name: 'sonar-scanner', type: 'hudson.plugins.sonar.SonarRunnerInstallation'
        //             withSonarQubeEnv("${SONARQUBE_ENV}") {
        //                 dir('mab_api') {
        //                     sh "${scannerHome}/bin/sonar-scanner"
        //                 }
        //             }
        //         }
        //     }
        // }
    }
}
