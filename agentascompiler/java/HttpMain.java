import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.InetSocketAddress;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.StandardCharsets;

public final class Main {
    private static final int BODY_LIMIT = 64 * 1024;
    private static final String PLAIN = "text/plain; charset=utf-8";

    public static void main(String[] args) throws IOException {
        int port = 8080;
        if (args.length != 0) {
            try {
                if (args.length != 2 || !"--port".equals(args[0])) {
                    throw new IllegalArgumentException();
                }
                port = Integer.parseInt(args[1]);
                if (port < 0 || port > 65535) {
                    throw new IllegalArgumentException();
                }
            } catch (IllegalArgumentException error) {
                System.err.println("Usage: java -jar <artifact> [--port <0-65535>]");
                System.exit(2);
            }
        }
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", port), 16);
        server.createContext("/", Main::handle);
        server.start();
        System.out.println("PORT " + server.getAddress().getPort());
        System.out.flush();
    }

    private static void handle(HttpExchange exchange) throws IOException {
        try {
            Response response;
            try {
                String body = readBody(exchange.getRequestBody());
                if (body == null) {
                    response = new Response(413, PLAIN, "request too large\n");
                } else {
                    response = Solution.handle(
                        exchange.getRequestMethod(), exchange.getRequestURI().toASCIIString(), body
                    );
                }
            } catch (CharacterCodingException error) {
                response = new Response(400, PLAIN, "invalid UTF-8\n");
            } catch (RuntimeException error) {
                response = new Response(500, PLAIN, "internal error\n");
            }
            if (response == null || response.status < 200 || response.status > 599
                    || response.contentType == null || !response.contentType.matches("[ -~]{1,128}")
                    || response.body == null || response.body.length() > BODY_LIMIT) {
                response = new Response(500, PLAIN, "invalid response\n");
            }
            byte[] body = response.body.getBytes(StandardCharsets.UTF_8);
            if (body.length > BODY_LIMIT) {
                response = new Response(500, PLAIN, "invalid response\n");
                body = response.body.getBytes(StandardCharsets.UTF_8);
            }
            exchange.getResponseHeaders().set("Content-Type", response.contentType);
            boolean sendBody = body.length > 0 && !"HEAD".equals(exchange.getRequestMethod())
                && response.status != 204 && response.status != 205 && response.status != 304;
            exchange.sendResponseHeaders(response.status, sendBody ? body.length : -1);
            if (sendBody) {
                exchange.getResponseBody().write(body);
            }
        } finally {
            exchange.close();
        }
    }

    private static String readBody(InputStream input) throws IOException {
        ByteArrayOutputStream body = new ByteArrayOutputStream();
        byte[] buffer = new byte[4096];
        for (int count; (count = input.read(buffer)) != -1;) {
            if (body.size() + count > BODY_LIMIT) {
                return null;
            }
            body.write(buffer, 0, count);
        }
        return StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(body.toByteArray())).toString();
    }
}

final class Response {
    final int status;
    final String contentType;
    final String body;

    Response(int status, String contentType, String body) {
        this.status = status;
        this.contentType = contentType;
        this.body = body;
    }
}
