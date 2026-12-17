"""Command extraction from lab-page bash, and the profile rule."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import check_lab as cl  # noqa: E402

PH = cl.PLACEHOLDER


def argvs(text):
    return [c.argv for c in cl.extract_commands(text)]


def aws(text):
    return [c for c in cl.extract_commands(text) if cl.is_aws(c)]


def test_continuations_join_one_command():
    cmds = argvs("aws ec2 describe-vpcs \\\n  --profile sandbox \\\n  --query 'Vpcs[0]'\n")
    assert cmds == [["aws", "ec2", "describe-vpcs", "--profile", "sandbox", "--query", "Vpcs[0]"]]


def test_command_substitution_is_extracted_and_replaced_by_placeholder():
    cmds = cl.extract_commands('VPC=$(aws ec2 describe-vpcs --profile sandbox --query "Vpcs[0].VpcId")\n'
                               'aws ec2 delete-vpc --profile sandbox --vpc-id "$VPC"\n')
    assert [c.argv[:3] for c in cmds] == [["aws", "ec2", "describe-vpcs"], ["aws", "ec2", "delete-vpc"]]
    outer = cmds[1]
    assert outer.argv[-1] == PH and outer.words[-1].vars == ["$VPC"]
    assert cmds[0].line == 0 and cmds[1].line == 1


def test_nested_substitution_inside_double_quotes_and_for_loop():
    text = ('PS=$(for ps in $(aws sso-admin list-permission-sets --profile default --query "x[]"); do\n'
            '  aws sso-admin describe-permission-set --profile default --permission-set-arn "$ps"\n'
            'done | awk \'{print $2}\')\n')
    names = [c.argv[:3] for c in aws(text)]
    assert ["aws", "sso-admin", "list-permission-sets"] in names
    assert ["aws", "sso-admin", "describe-permission-set"] in names
    assert not any(c.argv[0] in ("for", "do", "done") for c in cl.extract_commands(text))


def test_pipes_and_lists_split_commands():
    cmds = argvs("aws s3 ls --profile sandbox | grep x && aws sts get-caller-identity --profile sandbox; echo done || true")
    assert [c[0] for c in cmds] == ["aws", "grep", "aws", "echo", "true"]


def test_subshell_and_redirections():
    cmds = argvs("(cd infra && npx cdk synth > /tmp/out.txt 2>&1)\naws s3 cp a.txt s3://b/ --profile sandbox 2>/dev/null")
    assert cmds[0] == ["cd", "infra"]
    assert cmds[1] == ["npx", "cdk", "synth"]
    assert cmds[2] == ["aws", "s3", "cp", "a.txt", "s3://b/", "--profile", "sandbox"]


def test_heredoc_body_is_skipped():
    text = "cat <<'EOF' > policy.json\naws not a command\nEOF\naws sts get-caller-identity --profile sandbox\n"
    cmds = argvs(text)
    assert cmds == [["cat"], ["aws", "sts", "get-caller-identity", "--profile", "sandbox"]]
    assert cl.extract_commands(text)[1].line == 3


def test_comments_are_ignored_but_hash_inside_words_is_kept():
    cmds = argvs("# aws s3 ls\naws s3 ls --profile sandbox  # list\necho a#b\n")
    assert cmds == [["aws", "s3", "ls", "--profile", "sandbox"], ["echo", "a#b"]]


def test_angle_placeholders_are_values_not_redirections():
    (cmd,) = aws("aws iam get-role --profile sandbox --role-name <role-name> --query 'Role.Arn'")
    assert cmd.argv == ["aws", "iam", "get-role", "--profile", "sandbox", "--role-name", PH, "--query", "Role.Arn"]
    assert cmd.words[6].vars == ["<role-name>"]
    assert "<role-name>" in cmd.text


def test_literal_assignment_is_substituted():
    cmds = aws("REGION=us-east-1\naws s3 ls --profile sandbox --region $REGION\n")
    assert cmds[0].argv[-1] == "us-east-1" and not cmds[0].words[-1].placeholder


def test_single_quotes_keep_dollars_and_double_quotes_expand():
    (cmd,) = aws("aws logs filter-log-events --profile sandbox --filter-pattern '$x' --log-group-name \"/a/$G\"")
    assert cmd.argv[6] == "$x"
    assert cmd.argv[8] == "/a/" + PH


def test_prefix_keywords_and_env_assignments_stripped():
    cmds = argvs("if aws sts get-caller-identity --profile sandbox; then echo ok; fi\nAWS_PAGER= aws s3 ls --profile sandbox\n")
    assert cmds[0][:2] == ["aws", "sts"]
    assert ["echo", "ok"] in cmds
    assert ["aws", "s3", "ls", "--profile", "sandbox"] in cmds


# ---------------------------------------------------------------- profile rule

def problem(text):
    (cmd,) = aws(text)
    return cl.profile_problem(cmd)


def test_profile_rule():
    assert problem("aws sts get-caller-identity --profile sandbox") == (None, "sandbox")
    assert problem("aws organizations list-roots --profile=default") == (None, "default")
    msg, _ = problem("aws sts get-caller-identity")
    assert "bare" in msg
    msg, prof = problem("aws s3 ls --profile prod")
    assert prof == "prod" and "only sandbox, default or sandbox-breakglass" in msg
    msg, _ = problem('aws s3 ls --profile "$P"')
    assert "variable" in msg


def test_profile_exemptions():
    assert problem("aws sso login") == (None, None)
    assert problem("aws configure set region us-west-2 --profile x") == (None, None)
    assert problem("aws configure list") == (None, None)


def test_global_options_before_service():
    (cmd,) = aws("aws --profile sandbox --region us-east-1 s3api list-buckets")
    assert cl.aws_service_op(cmd.argv) == ("s3api", "list-buckets")


def test_zsh_glob_and_brace_detection():
    (cmd,) = aws("aws ec2 describe-vpcs --profile sandbox --query Vpcs[0].VpcId --filters 'Name=x,Values=[a]' x{a,b}")
    words = {w.raw: w.zsh_expands() for w in cmd.words}
    assert "glob" in words["Vpcs[0].VpcId"]
    assert words["'Name=x,Values=[a]'"] is None
    assert "brace" in words["x{a,b}"]
