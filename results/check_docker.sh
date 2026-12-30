#!/usr/bin/env bash
# 在这台电脑上用真正的 Docker 把整个项目跑一遍,把结果写到
# ~/claude-science/docker-check/ ,供 Claude 检查。大约 10 分钟。
#
# 它只操作 test-name-miner 这一个项目的容器。它不会读取或记录 .env 里的 token。
# 这个脚本不属于项目,不用上传 GitHub。

project="$HOME/claude-science/test-name-miner"
out="$HOME/claude-science/docker-check"

say() { echo; echo "== $*"; }
fail() { echo; echo "!! $*"; echo "请回到聊天里告诉我,我来看 docker-check 里的日志。"; exit 1; }

[ -f "$project/docker-compose.yml" ] || fail "找不到 $project/docker-compose.yml,请先运行 cp 那一行命令。"
rm -rf "$out"; mkdir -p "$out"; cd "$project" || exit 1

say "1/8 检查 Docker"
docker="docker"
how="已经在运行"
if ! docker info >/dev/null 2>&1; then
  echo "Docker 还没启动,或者当前用户没有权限。下面要用 sudo,请输入 Ubuntu 的密码。"
  sudo -v || fail "没有 sudo 权限,无法启动 Docker。"
  if ! sudo docker info >/dev/null 2>&1; then
    how="service"
    sudo service docker start >"$out/service.txt" 2>&1
    sleep 4
    if ! sudo docker info >/dev/null 2>&1; then
      # 旧版 WSL 没有 systemd,这时直接在后台启动 Docker 的主程序。
      how="dockerd"
      sudo sh -c 'nohup setsid dockerd >/var/log/dockerd-wsl.log 2>&1 &'
      for _ in $(seq 40); do sudo docker info >/dev/null 2>&1 && break; sleep 1; done
    fi
  fi
  docker info >/dev/null 2>&1 || docker="sudo docker"
fi
$docker info >"$out/docker-info.txt" 2>&1 || {
  sudo tail -n 80 /var/log/dockerd-wsl.log >"$out/dockerd.log" 2>&1
  fail "Docker 没有启动成功。"
}
echo "启动方式:$how;命令:$docker" | tee "$out/docker-start.txt"
{ $docker version; $docker compose version; $docker buildx version; uname -r; } >"$out/versions.txt" 2>&1
echo "正常:$($docker version --format '{{.Server.Version}}')"

say "2/8 准备配置"
[ -f .env ] || cp .env.example .env
port=$(sed -n 's/^WEB_PORT=\([0-9][0-9]*\).*/\1/p' .env); port=${port:-8080}
running=$($docker compose ps --quiet visualizer 2>/dev/null)
if [ -z "$running" ] && (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
  echo "端口 $port 已被别的程序占用,改用 8090。"
  sed -i 's/^WEB_PORT=.*/WEB_PORT=8090/' .env; port=8090
fi
if grep -q '^GITHUB_TOKEN=..*' .env; then echo "有 token"; else echo "没有 token,也能运行"; fi | tee "$out/token.txt"
api="http://localhost:$port/api/ranking"
numbers() { curl -s -m 10 "$api?top=5&functions=all" | tee "$out/$1.json" | python3 -c 'import json, sys
d = json.load(sys.stdin); print("  仓库", d["repositories"], " 测试", d["tests"], " 全部函数", d["functions"])'; }

say "3/8 构建镜像(第一次要下载官方镜像,需要几分钟)"
set -o pipefail
$docker compose build --progress plain 2>&1 | tee "$out/build.log" | grep --line-buffered -E '^#[0-9]+ (\[|DONE|ERROR)|rror' | cut -c1-110
[ "${PIPESTATUS[0]}" = 0 ] || fail "构建失败。"
{ $docker compose run --rm --no-deps miner python --version
  $docker compose run --rm --no-deps miner git --version
  $docker compose run --rm --no-deps miner head -2 /etc/os-release
  $docker compose run --rm --no-deps miner id
  $docker compose run --rm --no-deps redis redis-server --version; } >"$out/images.txt" 2>&1
grep -E '^(Python|git version|Redis)' "$out/images.txt"

say "4/8 在容器里运行单元测试"
$docker compose run --rm --build miner-tests >"$out/miner-tests.txt" 2>&1; echo "exit $?" >>"$out/miner-tests.txt"
$docker compose run --rm --build visualizer-tests >"$out/visualizer-tests.txt" 2>&1; echo "exit $?" >>"$out/visualizer-tests.txt"
grep -hE '(passed|failed|error)' "$out/miner-tests.txt" "$out/visualizer-tests.txt"

say "5/8 启动三个容器,等第一批词出现"
$docker compose down --volumes >/dev/null 2>&1
begin=$(date +%s)
$docker compose up --detach >"$out/up.log" 2>&1 || fail "启动失败。"
for _ in $(seq 240); do
  curl -s -m 5 "$api?top=1" 2>/dev/null | grep -q '"word"' && break
  sleep 1
done
echo "从启动到第一批词:$(($(date +%s) - begin)) 秒" | tee "$out/first-words.txt"
$docker compose ps | tee "$out/ps.txt"

say "6/8 让 miner 连续工作 4 分钟"
for minute in 1 2 3 4; do sleep 60; numbers "after-$minute-min"; done

say "7/8 模拟故障:强行终止 miner,重启 Redis 和 visualizer"
$docker compose kill miner >/dev/null 2>&1; sleep 3; numbers "miner-killed"
$docker compose start miner >/dev/null 2>&1; sleep 15
$docker compose restart redis >/dev/null 2>&1; sleep 15
$docker compose restart visualizer >/dev/null 2>&1; sleep 15; numbers "after-restarts"

say "8/8 停止,核对数据,再继续"
begin=$(date +%s%N)
$docker compose stop miner >/dev/null 2>&1
echo "miner 停止用时:$((($(date +%s%N) - begin) / 1000000)) 毫秒" | tee "$out/stop-time.txt"
sleep 3
curl -s -m 10 "$api?top=500&hide=&functions=all" >"$out/final-all.json"
curl -s -m 10 "$api?top=500&hide=" >"$out/final-tests.json"
$docker compose exec -T redis redis-cli --raw XRANGE repositories - + >"$out/events.txt"
$docker compose exec -T redis redis-cli SCARD finished >"$out/finished.txt"
$docker compose logs --no-color >"$out/logs.txt" 2>&1
$docker compose start miner >/dev/null 2>&1
$docker compose ps >"$out/ps-end.txt"
numbers "end"
touch "$out/done"

say "全部跑完。请回到聊天里告诉我“跑完了”。"
echo "容器还在运行。现在可以在浏览器里打开 http://localhost:$port 看页面。"
echo "想停下来就运行:cd ~/claude-science/test-name-miner && $docker compose stop"
