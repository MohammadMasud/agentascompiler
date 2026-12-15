import java.util.Locale;

final class Solution {
    public static Response handle(String method, String path, String body) {
        if ("/health".equals(path)) {
            return "GET".equals(method) ? text(200, "ok\n") : text(405, "method not allowed\n");
        }
        if ("/uppercase".equals(path)) {
            return "POST".equals(method)
                ? text(200, body.toUpperCase(Locale.ROOT))
                : text(405, "method not allowed\n");
        }
        return text(404, "not found\n");
    }

    private static Response text(int status, String body) {
        return new Response(status, "text/plain; charset=utf-8", body);
    }
}
