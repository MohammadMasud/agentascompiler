import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.TimeUnit;

public final class Probe {
    private static final int OUTPUT_LIMIT = 12 * 1024;

    public static void main(String[] args) throws Exception {
        List<String> request = Files.readAllLines(Paths.get(args[2]), StandardCharsets.US_ASCII);
        List<String> command = new ArrayList<>();
        command.add(Paths.get(System.getProperty("java.home"), "bin", "java").toString());
        command.add("-Dfile.encoding=UTF-8");
        command.add("-Xmx96m");
        command.add("-jar");
        command.add(args[1]);
        boolean cli = "cli".equals(args[0]);
        if (cli) {
            for (String value : request) {
                command.add(decode(value));
            }
        } else {
            command.add("--port");
            command.add("0");
        }

        Path work = Files.createTempDirectory("aac-probe-");
        Path stdout = work.resolve("stdout");
        Path stderr = work.resolve("stderr");
        Process child = null;
        try {
            child = new ProcessBuilder(command).directory(work.toFile())
                .redirectOutput(stdout.toFile()).redirectError(stderr.toFile()).start();
            child.getOutputStream().close();
            if (cli) {
                if (!child.waitFor(8, TimeUnit.SECONDS)) {
                    throw new IOException("CLI process timed out");
                }
                report(child.exitValue(), readFile(stdout), readFile(stderr));
            } else {
                probeHttp(awaitPort(child, stdout), request);
            }
        } catch (IOException error) {
            if (Files.exists(stderr)) {
                try {
                    System.err.write(readFile(stderr));
                } catch (IOException logError) {
                    error.addSuppressed(logError);
                }
            }
            throw error;
        } finally {
            if (child != null && child.isAlive()) {
                child.destroyForcibly();
                child.waitFor();
            }
            Files.deleteIfExists(stdout);
            Files.deleteIfExists(stderr);
            Files.deleteIfExists(work);
        }
    }

    private static int awaitPort(Process child, Path stdout) throws IOException, InterruptedException {
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(8);
        while (System.nanoTime() < deadline) {
            if (Files.exists(stdout)) {
                String ready = new String(readFile(stdout), StandardCharsets.US_ASCII);
                int newline = ready.indexOf('\n');
                if (newline >= 0) {
                    String line = ready.substring(0, newline).trim();
                    if (!line.matches("PORT [0-9]{1,5}")) {
                        throw new IOException("HTTP process returned an invalid startup message");
                    }
                    int port = Integer.parseInt(line.substring(5));
                    if (port > 0 && port <= 65535) {
                        return port;
                    }
                    throw new IOException("HTTP process reported an invalid port");
                }
            }
            if (!child.isAlive()) {
                throw new IOException("HTTP process exited before reporting its port");
            }
            Thread.sleep(30);
        }
        throw new IOException("HTTP process timed out during startup");
    }

    private static void probeHttp(int port, List<String> request) throws IOException {
        String method = decode(request.get(0));
        String path = decode(request.get(1));
        byte[] payload = Base64.getDecoder().decode(request.get(2));
        try (Socket socket = new Socket()) {
            socket.connect(new InetSocketAddress("127.0.0.1", port), 2500);
            socket.setSoTimeout(3500);
            String headers = method + " " + path + " HTTP/1.1\r\nHost: 127.0.0.1:"
                + port + "\r\nConnection: close\r\nContent-Type: text/plain; charset=utf-8\r\n"
                + "Content-Length: " + payload.length + "\r\n\r\n";
            socket.getOutputStream().write(headers.getBytes(StandardCharsets.US_ASCII));
            socket.getOutputStream().write(payload);
            socket.getOutputStream().flush();
            InputStream in = new BufferedInputStream(socket.getInputStream());
            String[] status = readLine(in).split(" ", 3);
            if (status.length < 2 || !status[0].startsWith("HTTP/") || !status[1].matches("[2-5][0-9]{2}")) {
                throw new IOException("invalid HTTP status line");
            }
            String contentType = "";
            int length = -1;
            int headerCount = 0;
            for (String line; !(line = readLine(in)).isEmpty();) {
                if (++headerCount > 64) {
                    throw new IOException("too many HTTP response headers");
                }
                String lower = line.toLowerCase(Locale.ROOT);
                if (lower.startsWith("content-type:")) {
                    contentType = line.substring(13).trim();
                } else if (lower.startsWith("content-length:")) {
                    String value = line.substring(15).trim();
                    if (!value.matches("[0-9]{1,6}")) {
                        throw new IOException("invalid HTTP content length");
                    }
                    length = Integer.parseInt(value);
                }
            }
            report(Integer.parseInt(status[1]), readBody(in, length), contentType.getBytes(StandardCharsets.US_ASCII));
        }
    }

    private static String readLine(InputStream stream) throws IOException {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        for (int value; (value = stream.read()) >= 0;) {
            if (value == '\n') {
                return new String(bytes.toByteArray(), StandardCharsets.US_ASCII);
            }
            if (value != '\r') {
                bytes.write(value);
            }
            if (bytes.size() > 4096) {
                throw new IOException("HTTP response header exceeded 4 KiB");
            }
        }
        throw new IOException("HTTP response ended in headers");
    }

    private static byte[] readBody(InputStream stream, int length) throws IOException {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        while (length < 0 || bytes.size() < length) {
            int value = stream.read();
            if (value < 0) {
                if (length >= 0) {
                    throw new IOException("HTTP response ended before the declared content length");
                }
                break;
            }
            if (bytes.size() >= OUTPUT_LIMIT) {
                throw new IOException("HTTP body exceeded 12 KiB");
            }
            bytes.write(value);
        }
        return bytes.toByteArray();
    }

    private static byte[] readFile(Path path) throws IOException {
        try (InputStream input = Files.newInputStream(path)) {
            return readBody(input, -1);
        }
    }

    private static String decode(String value) {
        return new String(Base64.getDecoder().decode(value), StandardCharsets.UTF_8);
    }

    private static void report(int status, byte[] first, byte[] second) {
        System.out.println("AAC_RESULT");
        System.out.println(status);
        System.out.println(Base64.getEncoder().encodeToString(first));
        System.out.println(Base64.getEncoder().encodeToString(second));
    }
}
