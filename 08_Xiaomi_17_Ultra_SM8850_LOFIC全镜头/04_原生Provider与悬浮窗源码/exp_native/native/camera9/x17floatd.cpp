#include <sys/socket.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <poll.h>
#include <signal.h>
#include <unistd.h>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

namespace {
volatile sig_atomic_t g_stop = 0;
void on_signal(int) { g_stop = 1; }

bool send_all(int fd, const std::string& data) {
    size_t off = 0;
    while (off < data.size()) {
        ssize_t n = ::send(fd, data.data() + off, data.size() - off, MSG_NOSIGNAL);
        if (n > 0) off += size_t(n);
        else if (n < 0 && errno == EINTR) continue;
        else return false;
    }
    return true;
}

std::string run_script(const char* script, const char* arg) {
    int pfd[2];
    if (::pipe(pfd) != 0) return "{\"ok\":false,\"error\":\"pipe failed\"}\n";
    pid_t pid = ::fork();
    if (pid < 0) {
        ::close(pfd[0]);
        ::close(pfd[1]);
        return "{\"ok\":false,\"error\":\"fork failed\"}\n";
    }
    if (pid == 0) {
        ::dup2(pfd[1], STDOUT_FILENO);
        ::dup2(pfd[1], STDERR_FILENO);
        ::close(pfd[0]);
        ::close(pfd[1]);
        const char* argv[] = {"/system/bin/sh", script, arg, nullptr};
        ::execv("/system/bin/sh", const_cast<char* const*>(argv));
        ::_exit(127);
    }
    ::close(pfd[1]);
    std::string out;
    char buf[512];
    while (out.size() < 3500) {
        pollfd pf{pfd[0], POLLIN, 0};
        int pr = ::poll(&pf, 1, 15000);
        if (pr <= 0) break;
        ssize_t n = ::read(pfd[0], buf, sizeof(buf));
        if (n > 0) out.append(buf, size_t(n));
        else if (n < 0 && errno == EINTR) continue;
        else break;
    }
    ::close(pfd[0]);
    int status = 0;
    ::waitpid(pid, &status, 0);

    // Extract last JSON object line
    std::string last_json;
    size_t pos = 0;
    while (pos < out.size()) {
        size_t nl = out.find('\n', pos);
        std::string line = (nl == std::string::npos) ? out.substr(pos) : out.substr(pos, nl - pos);
        while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
        if (!line.empty() && line.front() == '{' && line.back() == '}') last_json = line;
        if (nl == std::string::npos) break;
        pos = nl + 1;
    }
    if (last_json.empty()) return "{\"ok\":false,\"error\":\"抓拍脚本无有效返回\"}\n";
    return last_json + "\n";
}
} // namespace

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    const uid_t allowed_uid = static_cast<uid_t>(std::strtoul(argv[1], nullptr, 10));
    const char* script = argv[2];
    if (allowed_uid == 0 || !script || script[0] != '/') return 2;

    ::signal(SIGPIPE, SIG_IGN);
    ::signal(SIGTERM, on_signal);
    ::signal(SIGINT, on_signal);

    int srv = ::socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (srv < 0) return 1;
    sockaddr_un addr{};
    addr.sun_family = AF_UNIX;
    const char* name = "x17-camera9-floatdng";
    const size_t nlen = std::strlen(name);
    addr.sun_path[0] = '\0';
    std::memcpy(addr.sun_path + 1, name, nlen);
    const socklen_t alen = socklen_t(offsetof(sockaddr_un, sun_path) + 1 + nlen);
    if (::bind(srv, reinterpret_cast<sockaddr*>(&addr), alen) != 0) {
        ::close(srv);
        return 1;
    }
    if (::listen(srv, 4) != 0) {
        ::close(srv);
        return 1;
    }

    while (!g_stop) {
        pollfd pf{srv, POLLIN, 0};
        int pr = ::poll(&pf, 1, 1000);
        if (pr <= 0) continue;
        int cli = ::accept4(srv, nullptr, nullptr, SOCK_CLOEXEC);
        if (cli < 0) continue;

        ucred cred{};
        socklen_t clen = sizeof(cred);
        if (::getsockopt(cli, SOL_SOCKET, SO_PEERCRED, &cred, &clen) != 0 ||
            (cred.uid != allowed_uid && cred.uid != 0)) {
            send_all(cli, "{\"ok\":false,\"error\":\"unauthorized\"}\n");
            ::close(cli);
            continue;
        }

        pollfd cpf{cli, POLLIN, 0};
        std::string cmd;
        if (::poll(&cpf, 1, 2000) > 0) {
            char buf[64];
            ssize_t n = ::recv(cli, buf, sizeof(buf) - 1, 0);
            if (n > 0) {
                buf[n] = '\0';
                cmd.assign(buf, size_t(n));
                while (!cmd.empty() && (cmd.back() == '\n' || cmd.back() == '\r' || cmd.back() == ' '))
                    cmd.pop_back();
            }
        }
        if (cmd == "SNAP") {
            send_all(cli, run_script(script, "snap"));
        } else if (cmd == "STATUS") {
            send_all(cli, run_script(script, "status"));
        } else {
            send_all(cli, "{\"ok\":false,\"error\":\"unknown command\"}\n");
        }
        ::close(cli);
    }
    ::close(srv);
    return 0;
}
