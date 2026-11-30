param(
    [string] $Region = 'us-east-1',
    [string] $StackName = 'kpi-claro',
    [ValidateSet('nano', 'micro')]
    [string] $Power = 'nano'
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

$repository = gh repo view --json nameWithOwner --jq .nameWithOwner
$oidc = gh api "repos/$repository/actions/oidc/customization/sub" | ConvertFrom-Json
if (-not $oidc.use_default) {
    throw 'El repositorio tiene una configuración OIDC personalizada. Revisa el subject exacto antes de aprovisionar.'
}
$prefix = $oidc.sub_claim_prefix
if (-not $prefix) { $prefix = "repo:$repository" }
$subject = "${prefix}:ref:refs/heads/main"

$providers = aws iam list-open-id-connect-providers --output json --no-cli-pager | ConvertFrom-Json
$existingProvider = $providers.OpenIDConnectProviderList | Where-Object { $_.Arn -like '*:oidc-provider/token.actions.githubusercontent.com' }
$reuse = if ($existingProvider) { 'true' } else { 'false' }
$stack = aws cloudformation list-stacks --region $Region --query "StackSummaries[?StackName=='$StackName' && StackStatus!='DELETE_COMPLETE'].StackName | [0]" --output text --no-cli-pager
if ($stack -eq $StackName) {
    $reuse = aws cloudformation describe-stacks --region $Region --stack-name $StackName `
        --query "Stacks[0].Parameters[?ParameterKey=='ReuseGitHubOidcProvider'].ParameterValue | [0]" --output text --no-cli-pager
}
$templatePath = Join-Path $PSScriptRoot 'lightsail.yml'
aws cloudformation validate-template --region $Region --template-body "file://$templatePath" --no-cli-pager | Out-Null
aws cloudformation deploy --region $Region --stack-name $StackName --template-file $templatePath `
    --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset --no-cli-pager `
    --parameter-overrides "GitHubRepository=$repository" "GitHubOidcSubject=$subject" "ReuseGitHubOidcProvider=$reuse" "Power=$Power"

$outputs = aws cloudformation describe-stacks --region $Region --stack-name $StackName `
    --query 'Stacks[0].Outputs' --output json --no-cli-pager | ConvertFrom-Json
$values = @{}
foreach ($output in $outputs) { $values[$output.OutputKey] = $output.OutputValue }

gh variable set AWS_REGION --repo $repository --body $Region
gh variable set AWS_ROLE_ARN --repo $repository --body $values.RoleArn
gh variable set LIGHTSAIL_SERVICE --repo $repository --body $values.LightsailService
Write-Output "Endpoint asignado por Lightsail: $($values.DemoUrl)"
