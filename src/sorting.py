"""Sorts libraries without an AI: first data/catalog.txt, written once for all apps, then the
rules below for what is not in it. A rule only looks at the name and at what the library
says about itself, so the page marks its result as "sorted automatically"."""
import fnmatch
import functools
import re

RULES = [  # the first that fits wins: (group, in the name, in the description)
    ("build", r"(^|[-_/.:@])(test(s|ing|er)?|lint(er)?|mock(s|ito)?|eslint|babel|webpack|rollup|esbuild|vite|postcss|autoprefixer|sass|loader|codegen|compiler|gradle|jest|storybook|nodemon|cross-env|rimraf|turbo|nx|husky|bindgen|pkg-config|debug[-_]?bar|ide-helper)([-_/.:@]|$)|gradle-plugin|\.plugin$|-stubs?$",
     r"\b(test(ing)? (framework|library|utilit|runner|tool)|linter|bundler|build (tool|script|system)|code generat|for development|mocking|formatter for|type definitions)"),
    ("ai", r"(^|[-_/.:])(llama|openai|anthropic|ollama|torch|tensorflow|onnx(runtime)?|langchain|huggingface|transformers|whisper|mlkit|tesseract|ocr\w*|insightface|scikit-learn|gemini)([-_/.:]|$)",
     r"\b(machine learning|neural|language model|llm|speech recognition|text recognition|face (detection|recognition)|embeddings?)\b"),
    ("assets", r"(^|[-_/.:@])(fonts?|icons?|fontawesome|font-awesome|emoji|glyph\w*|simple-icons|mdi|material-icons|fontsource|octicons)([-_/.:]|$)|^file:font", r"\b(icon (set|font|pack|library)|icons for|web ?fonts?|emoji)\b"),
    ("media", r"(^|[-_/.:])(image\w*|video\w*|audio\w*|media\w*|camera\w*|photo\w*|ffmpeg\w*|av(codec|format|util|filter|device|if)|swscale|swresample|webp(mux|demux)?|jpe?g\w*|jxl\w*|png\w*|gif\w*|svg\w*|tiff\w*|heif\w*|hls\w*|exif\w*|pdf\w*|opus\w*|vorbis\w*|mp3\w*|mp4\w*|x26[45]\w*|vpx\w*|dav1d\w*|mpv|ass|barcode\w*|qr[-_]?(code)?\w*|zxing\w*|sharp|skia\w*|sound\w*|player|exoplayer|glide|coil|imagick|ghostscript|poppler\w*|magick\w*|theora\w*|lame\w*|lcms\w*|thumb\w*|rtp|webrtc\w*|canvas)([-_/.:]|$)",
     r"\b(images?|videos?|audio|codec|camera|pdfs?|jpeg|png|svg|exif|barcodes?|qr codes?|media player|thumbnails?|subtitles?|music)\b"),
    ("online", r"(^|[-_/.:@])(https?|http2|fetch|axios|oauth\w*|oidc|openid\w*|saml\w*|ldap\w*|smtp|imap|pop3|mail\w*|nodemailer|websockets?|socket(\.io)?|grpc\w*|graphql\w*|apollo|s3|aws\w*|azure\w*|gcp|gcloud|firebase\w*|webhooks?|dns|dnsx?|mqtt|ssh\w*|sftp|ftp|proxy|okhttp|ktor|retrofit|alamofire|guzzle\w*|faraday|requests|urllib3|aiohttp|reqwest|hyper|sentry\w*|telemetry|opentelemetry\w*|stripe|push|fcm|updater|feed\w*|rss|bonjour|mdns|cronet|curl|tls|rustls\w*|openssl|network\w*|connectivity\w*|url[-_]launcher)([-_/.:]|$)",
     r"\b(http|https|web requests?|websockets?|rest api|api client|oauth2?|smtp|imap|e-?mails?|network(ing)?|tls|ssh|dns|webhooks?|push notifications?|sdk for|cloud|rss|proxy)\b"),
    ("data", r"(^|[-_/.:@])(sql\w*|\w*sql|sqlite\w*|\w*sqlite|postgres\w*|pg|pq|mysql\w*|mariadb\w*|redis\w*|ioredis|valkey|mongo\w*|database|db|orm|typeorm|knex|kysely|prisma|drift|room\w*|realm|hive|isar|json\w*|\w*json|gson|jackson\w*|yaml\w*|toml\w*|xml\w*|\w*xml|csv\w*|protobuf\w*|msgpack\w*|serde\w*|cbor|pars(er|e)\w*|markdown\w*|crypto\w*|hash\w*|bcrypt|argon2|sha\w*|md5|uuid\w*|ulid|zip\w*|gzip|zlib\w*|zstd\w*|brotli\w*|lz4\w*|tar|archive\w*|compress\w*|date\w*|time\w*|luxon|dayjs|moment|carbon|chrono|decimal\w*|lodash\w*|underscore|collections?|cache\w*|search|elasticsearch|meilisearch|tantivy|bleve|preferences|storage|minizip|botan|sodium|expat|icu\w*|charset|geo\w*|semver|validator|zod|joi|locale)([-_/.:]|$)",
     r"\b(database|sql|sqlite|postgres(ql)?|mysql|redis|json|yaml|toml|xml|csv|pars(er|es|ing)|serializ\w+|encod(er|ing)|decod(er|ing)|crypto\w*|encrypt\w*|hash(ing|es)?|uuids?|compress\w*|archives?|dates?|time ?zones?|orm|cache|search engine|full-text|markdown|data structures?|collections?|validation|storage|semver)\b"),
    ("interface", r"(^|[-_/.:@])(ui|react\w*|vue\w*|svelte\w*|angular|preact|solid|jquery\w*|bootstrap\w*|tailwind\w*|material\w*|compose\w*|widgets?|dialog\w*|modal|menu|theme\w*|css|layout\w*|animat\w*|motion|gtk\w*|qt\w*|egui|swiftui|recyclerview|appcompat|constraintlayout|chart\w*|d3|leaflet|maplibre\w*|mapbox\w*|codemirror\w*|monaco\w*|prosemirror\w*|tiptap\w*|editor|select2?|datepicker|carousel|scroll\w*|sortable\w*|drag\w*|toast\w*|tooltip|popper\w*|floating-ui|i18n\w*|l10n|intl\w*|gettext|localization\w*|handlebars|mustache|blade|twig|haml\w*|templ\w*|navigation|router|view(s|model|pager2?)?|turbo-rails|stimulus|simple[-_]form|htmx\S*|swagger-ui\S*)([-_/.:]|$)",
     r"\b(user interface|ui (components?|library|toolkit|kit|framework)|components? (for|library)|widgets?|dialogs?|css|animations?|charts?|text editor|template engine|templat(e|ing)|translations?|internationali[sz]ation|i18n|tooltips?|drag and drop|routing)\b"),
    ("system", r"(^|[-_/.:@])(core|kotlinx?|coroutines|stdlib|async\w*|tokio|futures|rx\w*|log(s|ger|ging)?|log4j\w*|slf4j|winston|pino|monolog|serilog|process\w*|thread\w*|path\w*|fs|fs-extra|file\w*|glob\w*|walk\w*|env|dotenv|config\w*|cli|commander|yargs|clap|cobra|inject\w*|di|koin|dagger|hilt|guice|express|fastify|nest\w*|koa|django\w*|flask|fastapi|rails\w*|laravel|spring\w*|quarkus\w*|symfony|puma|uvicorn|gunicorn|server|workers?|queue\w*|bull\w*|celery|sidekiq|jobs?|cron|scheduler|permissions?|notifications?|clipboard|device\w*|windows\w*|winapi|win32|objc\w*|libc|nix|dbus|x11\w*|wayland\w*|jni|ndk|ffi|usb|bluetooth|sensors?|work|lifecycle|activity|electron\w*|capacitor\w*|cordova\w*|expo\w*|react-native|jemalloc\w*|glib\w*|nginx|caddy|traefik|node|python|ruby|php|debian|alpine|ubuntu|distroless|metrics|prometheus|pcsc|xi|xtst|xkbcommon)([-_/.:]|$)",
     r"\b(asynchronous|async|logging|logger|dependency injection|web (application )?framework|http server|command[- ]line|file ?system|background jobs?|job queue|threads?|concurren\w+|permissions?|notifications?|clipboard|bindings (for|to)|operating system|native (module|api)|runtime|environment variables|configuration|middleware|metrics|error handling|errors?|utilit(y|ies))\b"),
]
RULES = [(group, re.compile(name, re.I), re.compile(about, re.I)) for group, name, about in RULES]
SHIPPED = {"font": "assets", "native": "system", "model": "ai"}


def by_rule(p):
    """The group of a package that is not in the catalog, or None."""
    if p["kind"] == "build":
        return "build"
    name = p["id"]
    for group, in_name, _ in RULES:
        if in_name.search(name) and (group != "build"):
            return group
    for group, _, in_about in RULES:
        if group != "build" and p.get("about") and in_about.search(p["about"]):
            return group
    return SHIPPED.get(p.get("sort"))


# ---------------------------------------------------------------- catalog.txt

COLUMNS = ("id", "name", "function", "packages")


class CatalogError(Exception):
    pass


def read_catalog(text):
    """One line per library: id | name | function | packages | a text per language | key=value ...
    The first line names the languages. "*" in a package stands for anything."""
    items, langs = [], None
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        cells = [c.strip() for c in line.split("|")]
        if langs is None:
            if tuple(cells[:4]) != COLUMNS or len(cells) < 5:
                raise CatalogError("data/catalog.txt: the first line has to be: id | name | function | packages | en | ...")
            langs = cells[4:]
            continue
        if len(cells) < 4 + len(langs):
            raise CatalogError(f"data/catalog.txt, line {number}: {len(cells)} columns instead of {4 + len(langs)}")
        item = {"id": cells[0], "name": cells[1], "function": cells[2], "packages": cells[3].split(), "use": dict(zip(langs, cells[4:])), "line": number}
        item.update(c.split("=", 1) for c in cells[4 + len(langs):] if "=" in c)
        items.append(item)
    return {"items": items}


def owners(catalog):
    """A function: package id -> catalog entry. An exact name comes before a pattern, a long pattern before a short one."""
    exact, patterns = {}, []
    for item in catalog["items"]:
        for p in item["packages"]:
            if "*" in p:
                patterns.append((-len(p), re.compile(fnmatch.translate(p.replace("[", "[[]"))), item))
            else:
                exact[p] = item
    patterns.sort(key=lambda t: t[0])

    @functools.cache
    def owner(package_id):
        return exact.get(package_id) or next((item for _, p, item in patterns if p.match(package_id)), None)
    return owner
