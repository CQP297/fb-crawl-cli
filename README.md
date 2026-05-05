# Facebook API CLI

Thư mục này dùng để test riêng lẻ các request Facebook GraphQL/HTML qua CLI, tách khỏi FastAPI/Celery crawler chính.

## 1. Tạo Config

```bash
uv run python -m facebook_api_cli.cli init-config
```

Hoặc copy file mẫu:

```bash
cp facebook_api_cli/config.example.json facebook_api_cli/config.json
```

`facebook_api_cli/config.json` chứa cookie, `fb_dtsg` và `lsd`, không commit file này.

## 2. Lấy Cookie, fb_dtsg Và lsd

### Cách 1: Parse cURL Từ Browser

Trong DevTools của Facebook:

1. Mở tab Network.
2. Lọc request `graphql`.
3. Right click request bất kỳ.
4. Chọn Copy -> Copy as cURL.
5. Lưu vào `curl.txt` hoặc truyền trực tiếp qua CLI.

```bash
uv run python -m facebook_api_cli.cli auth parse-curl \
  --curl-file curl.txt
```

Với fanpage timeline, nên copy đúng request `ProfileCometTimelineFeedRefetchQuery`.
CLI sẽ lưu thêm các GraphQL form params động như `__hs`, `__rev`, `__hsi`,
`__spin_*`, `jazoest`. Nếu config chỉ có cookie/token mà thiếu các params này,
Facebook có thể trả HTTP 200 nhưng body là lỗi `1357054`.

Hoặc:

```bash
uv run python -m facebook_api_cli.cli auth parse-curl \
  --curl "curl 'https://www.facebook.com/api/graphql/' -b 'c_user=...; xs=...' --data-raw 'fb_dtsg=...'"
```

### Cách 2: Chrome Login

Lệnh này mở Chrome bằng SeleniumBase, bạn login Facebook, sau đó quay lại terminal nhấn Enter để extract cookie và `fb_dtsg`.

```bash
uv run python -m facebook_api_cli.cli auth chrome-login
```

Tuỳ chọn data dir riêng:

```bash
uv run python -m facebook_api_cli.cli auth chrome-login \
  --chrome-data-dir facebook_api_cli/chromedata
```

Xem auth hiện tại ở dạng masked:

```bash
uv run python -m facebook_api_cli.cli auth show
```

## 3. Test Fanpage Timeline Posts

Request lấy từ `fb_crawler/spiders/post_spider.py` và `facebook_post_comment_scraper/post_scraper.py`.

- Friendly name: `ProfileCometTimelineFeedRefetchQuery`
- `doc_id`: `26992583990379276` (có thể đổi theo phiên bản Facebook; nếu DevTools có `doc_id` mới hơn thì truyền `--doc-id`)

```bash
uv run python -m facebook_api_cli.cli fanpage-posts \
  --fanpage-id 100019577483175 \
  --username somepage \
  --limit 10 \
  --doc-id 26992583990379276 \
  --output fanpage_posts.json
```

Query fanpage timeline cần dùng variables đầy đủ kiểu browser refetch (`afterTime`, `beforeTime`, `feedbackSource`,
`omitPinnedPost`, `postedBy`, `privacySelectorRenderLocation`, `stream_count` và các
`__relay_internal__pv__...relayprovider`). Nếu chỉ gửi variables tối giản (`count/cursor/id/feedLocation/renderLocation`)
Facebook vẫn trả post, nhưng thường thiếu UFI summary nên `engagement.reactions` và `shares_count` sẽ bằng 0.

Resolve fanpage id từ username/URL:

```bash
uv run python -m facebook_api_cli.cli fanpage-id \
  --url "https://www.facebook.com/shitlandktt"
```

Hoặc fetch posts trực tiếp bằng username/URL, CLI sẽ tự resolve `fanpage_id` trước:

```bash
uv run python -m facebook_api_cli.cli fanpage-posts \
  --url "https://www.facebook.com/shitlandktt" \
  --limit 10 \
  --output fanpage_posts.json
```

## 4. Test Regular Post

Request lấy từ `fb_crawler/parsers/permalink_parser.py`.

- `CometSinglePostDialogQuery`: `26468083612825385`
- `CometUFIReactionsDialogQuery`: `33437545572555426`

```bash
uv run python -m facebook_api_cli.cli post \
  --url "https://www.facebook.com/somepage/posts/pfbid..." \
  --output post.json
```

Nếu đã có `post_id` hoặc `story_id`, có thể truyền thêm:

```bash
uv run python -m facebook_api_cli.cli post \
  --url "https://www.facebook.com/somepage/posts/pfbid..." \
  --post-id 123456789 \
  --story-id "Uzpf..."
```

## 5. Test Reel

```bash
uv run python -m facebook_api_cli.cli reel \
  --url "https://www.facebook.com/reel/123456789" \
  --output reel.json
```

## 6. Test Comments

Request lấy từ `fb_crawler/spiders/comment_spider.py` và `facebook_post_comment_scraper/comment_scraper.py`.

- Friendly name: `CommentsListComponentsPaginationQuery`
- `doc_id`: `25550760954572974`

```bash
uv run python -m facebook_api_cli.cli comments \
  --post-id 123456789 \
  --max-comments 100 \
  --output comments.json
```

## 7. Test Replies

- Friendly name: `Depth1CommentsListPaginationQuery`
- `doc_id`: `26570577339199586`

`comment_feedback_id` và `expansion_token` có trong output comments dưới `_feedback_id` và `_expansion_token`.

```bash
uv run python -m facebook_api_cli.cli replies \
  --post-id 123456789 \
  --parent-comment-id 987654321 \
  --comment-feedback-id "..." \
  --expansion-token "..." \
  --output replies.json
```

## 8. Test Media/Photo Pagination

Request lấy từ `fb_crawler/spiders/post_spider.py` và `facebook_post_comment_scraper/single_post_image.py`.

- Friendly name: `CometPhotoRootContentQuery`
- `doc_id`: `26168653472729001`

```bash
uv run python -m facebook_api_cli.cli media \
  --post-id 123456789 \
  --node-id 456789123 \
  --max 20 \
  --output media.json
```

## Output

Raw response được lưu trong `facebook_api_cli/outputs/*.raw.txt`.

Parsed JSON được lưu trong `facebook_api_cli/outputs/*.json` hoặc file truyền qua `--output`.

Output luôn có wrapper:

```json
{
  "request": {
    "type": "fanpage-posts",
    "url": "https://www.facebook.com/api/graphql/",
    "doc_id": "25430544756617998",
    "friendly_name": "ProfileCometTimelineFeedRefetchQuery",
    "variables": {}
  },
  "response": {
    "status_code": 200,
    "raw_path": "facebook_api_cli/outputs/...raw.txt",
    "parsed_path": "facebook_api_cli/outputs/...json"
  },
  "parsed": {}
}
```

## Lưu Ý

- Facebook `doc_id` có thể thay đổi theo thời gian.
- Không commit `facebook_api_cli/config.json` vì chứa cookie/token.
- Không commit raw output nếu response chứa dữ liệu session hoặc thông tin nhạy cảm.
