import com.sun.net.httpserver.Headers;
import com.sun.net.httpserver.HttpContext;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpPrincipal;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.reflect.Method;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

public final class HttpContractCheck {
    public static void main(String[] args) throws Exception {
        Method handler = Main.class.getDeclaredMethod("handle", HttpExchange.class);
        handler.setAccessible(true);
        check(handler, "GET", "/health", bytes(""), 200, "ok\n");
        check(handler, "POST", "/uppercase", bytes("Café\n"), 200, "CAFÉ\n");
        check(handler, "GET", "/unknown", bytes(""), 404, "not found\n");
        check(handler, "GET", "/uppercase", bytes(""), 405, "method not allowed\n");
        check(handler, "POST", "/uppercase", new byte[]{(byte) 0xff}, 400, "invalid UTF-8\n");
        check(handler, "POST", "/uppercase", new byte[65537], 413, "request too large\n");
    }

    private static void check(Method handler, String method, String path,
                              byte[] input, int status, String body) throws Exception {
        Exchange exchange = new Exchange(method, path, input);
        handler.invoke(null, exchange);
        if (exchange.status != status || !exchange.closed
                || exchange.length != bytes(body).length
                || !Arrays.equals(exchange.output.toByteArray(), bytes(body))
                || !"text/plain; charset=utf-8".equals(exchange.response.getFirst("Content-Type"))) {
            throw new AssertionError(method + " " + path + " did not match the expected response");
        }
    }

    private static byte[] bytes(String text) {
        return text.getBytes(StandardCharsets.UTF_8);
    }

    private static final class Exchange extends HttpExchange {
        private final String method;
        private final URI uri;
        private final Headers request = new Headers();
        private final Headers response = new Headers();
        private final ByteArrayInputStream input;
        private final ByteArrayOutputStream output = new ByteArrayOutputStream();
        private int status;
        private long length;
        private boolean closed;

        Exchange(String method, String path, byte[] input) {
            this.method = method;
            this.uri = URI.create(path);
            this.input = new ByteArrayInputStream(input);
        }

        @Override public Headers getRequestHeaders() { return request; }
        @Override public Headers getResponseHeaders() { return response; }
        @Override public URI getRequestURI() { return uri; }
        @Override public String getRequestMethod() { return method; }
        @Override public HttpContext getHttpContext() { return null; }
        @Override public void close() { closed = true; }
        @Override public InputStream getRequestBody() { return input; }
        @Override public OutputStream getResponseBody() { return output; }
        @Override public void sendResponseHeaders(int status, long length) {
            this.status = status;
            this.length = length;
        }
        @Override public InetSocketAddress getRemoteAddress() { return null; }
        @Override public int getResponseCode() { return status; }
        @Override public InetSocketAddress getLocalAddress() { return null; }
        @Override public String getProtocol() { return "HTTP/1.1"; }
        @Override public Object getAttribute(String name) { return null; }
        @Override public void setAttribute(String name, Object value) { throw new UnsupportedOperationException(); }
        @Override public void setStreams(InputStream in, OutputStream out) { throw new UnsupportedOperationException(); }
        @Override public HttpPrincipal getPrincipal() { return null; }
    }
}
