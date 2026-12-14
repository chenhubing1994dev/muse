/*
 * main.m — Native iOS / iPadOS (UIKit + WKWebView) host for Muse Immortal (.ipa)
 *
 * Statically links Muse's Unified Fascon v1.0.0 Native Core (libmuse_fascon_core.a,
 * ABI v10007, 28 pillars including native IVF K-Means/int8 vector & BM25 arenas, AVX2/NEON RGB engines,
 * FIPS 202 SHA3-256, RFC 8439 ChaCha20-Poly1305, and NIST FIPS 204 ML-DSA-65 post-quantum signatures)
 * directly into the arm64 iOS Mach-O executable and exposes window.MuseFasconNative to the bundled UI.
 */

#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <WebKit/WebKit.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

extern uint32_t muse_fascon_core_abi_version(void);
extern int32_t muse_fascon_sha3_256(const uint8_t *data, size_t len, uint8_t *out32);
extern int32_t muse_fascon_random_bytes(uint8_t *out, size_t len);
extern int32_t muse_fascon_chacha20_poly1305_seal(
    const uint8_t *key32,
    const uint8_t *nonce12,
    const uint8_t *aad,
    size_t aad_len,
    const uint8_t *pt,
    size_t pt_len,
    uint8_t *ct,
    uint8_t *tag16
);
extern int32_t muse_fascon_chacha20_poly1305_open(
    const uint8_t *key32,
    const uint8_t *nonce12,
    const uint8_t *aad,
    size_t aad_len,
    const uint8_t *ct,
    size_t ct_len,
    const uint8_t *tag16,
    uint8_t *pt
);
extern int32_t muse_fascon_mldsa65_keygen(uint8_t *pk1952, uint8_t *sk4032);
extern int32_t muse_fascon_mldsa65_sign(
    const uint8_t *sk4032,
    const uint8_t *msg,
    size_t msg_len,
    const uint8_t *ctx,
    size_t ctx_len,
    uint8_t *sig3309
);
extern int32_t muse_fascon_mldsa65_verify(
    const uint8_t *pk1952,
    const uint8_t *msg,
    size_t msg_len,
    const uint8_t *ctx,
    size_t ctx_len,
    const uint8_t *sig3309
);

static NSString *MuseBytesToHex(const uint8_t *src, size_t len) {
    static const char kHex[] = "0123456789abcdef";
    char *buf = (char *)malloc(len * 2u + 1u);
    if (!buf) {
        return @"";
    }
    for (size_t i = 0; i < len; ++i) {
        buf[i * 2u] = kHex[(src[i] >> 4u) & 0x0Fu];
        buf[i * 2u + 1u] = kHex[src[i] & 0x0Fu];
    }
    buf[len * 2u] = '\0';
    NSString *result = [NSString stringWithUTF8String:buf];
    free(buf);
    return result ?: @"";
}

static NSString *MuseFasconSha3Hex(NSString *text) {
    NSData *data = [text dataUsingEncoding:NSUTF8StringEncoding];
    uint8_t digest[32];
    memset(digest, 0, sizeof(digest));
    int32_t rc = muse_fascon_sha3_256(
        (const uint8_t *)data.bytes,
        (size_t)data.length,
        digest
    );
    if (rc != 0) {
        return @"";
    }
    return MuseBytesToHex(digest, sizeof(digest));
}

static NSString *MuseFasconRunSelfTestJson(void) {
    uint32_t abi = muse_fascon_core_abi_version();

    // 1. FIPS 202 SHA3-256 probe
    const char *probe = "muse-ios-fascon-v1";
    uint8_t digest[32];
    memset(digest, 0, sizeof(digest));
    BOOL sha3Ok = (muse_fascon_sha3_256((const uint8_t *)probe, strlen(probe), digest) == 0);
    NSString *sha3Hex = sha3Ok ? MuseBytesToHex(digest, sizeof(digest)) : @"";

    // 2. RFC 8439 ChaCha20-Poly1305 AEAD roundtrip
    uint8_t key[32], nonce[12], tag[16], ct[32], pt[32];
    BOOL aeadOk = NO;
    if (muse_fascon_random_bytes(key, sizeof(key)) == 0 &&
        muse_fascon_random_bytes(nonce, sizeof(nonce)) == 0) {
        size_t plen = strlen(probe);
        if (muse_fascon_chacha20_poly1305_seal(
                key, nonce, (const uint8_t *)"muse-ios", 8u,
                (const uint8_t *)probe, plen, ct, tag) == 0 &&
            muse_fascon_chacha20_poly1305_open(
                key, nonce, (const uint8_t *)"muse-ios", 8u,
                ct, plen, tag, pt) == 0 &&
            memcmp(pt, probe, plen) == 0) {
            aeadOk = YES;
        }
    }

    // 3. NIST FIPS 204 ML-DSA-65 post-quantum signature roundtrip (heap-allocated)
    BOOL mldsaOk = NO;
    uint8_t *pk = (uint8_t *)calloc(1952u, 1u);
    uint8_t *sk = (uint8_t *)calloc(4032u, 1u);
    uint8_t *sig = (uint8_t *)calloc(3309u, 1u);
    if (pk && sk && sig) {
        if (muse_fascon_mldsa65_keygen(pk, sk) == 0 &&
            muse_fascon_mldsa65_sign(sk, (const uint8_t *)probe, strlen(probe),
                                     (const uint8_t *)"muse", 4u, sig) == 0 &&
            muse_fascon_mldsa65_verify(pk, (const uint8_t *)probe, strlen(probe),
                                       (const uint8_t *)"muse", 4u, sig) == 0) {
            mldsaOk = YES;
        }
    }
    free(pk);
    free(sk);
    free(sig);

    NSDictionary *payload = @{
        @"ok": @((abi >= 10007u) && sha3Ok && aeadOk && mldsaOk),
        @"platform": @"ios-arm64",
        @"abi_version": @(abi),
        @"pillars": @(28),
        @"sha3_ok": @(sha3Ok),
        @"aead_ok": @(aeadOk),
        @"mldsa65_ok": @(mldsaOk),
        @"sha3_probe": sha3Hex,
    };
    NSData *jsonData = [NSJSONSerialization dataWithJSONObject:payload options:0 error:nil];
    if (!jsonData) {
        return @"{\"ok\":false,\"platform\":\"ios-arm64\"}";
    }
    return [[NSString alloc] initWithData:jsonData encoding:NSUTF8StringEncoding] ?: @"{}";
}

static NSString *MuseJsonStringLiteral(NSString *value) {
    NSArray *box = @[ value ?: @"" ];
    NSData *data = [NSJSONSerialization dataWithJSONObject:box options:0 error:nil];
    if (!data || data.length < 2) {
        return @"\"\"";
    }
    NSString *arr = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    return [arr substringWithRange:NSMakeRange(1, arr.length - 2)];
}

@interface MuseRootViewController : UIViewController <WKScriptMessageHandler>
@property (nonatomic, strong) WKWebView *webView;
@end

@implementation MuseRootViewController

- (UIStatusBarStyle)preferredStatusBarStyle {
    return UIStatusBarStyleLightContent;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    UIColor *bg = [UIColor colorWithRed:15.0 / 255.0 green:20.0 / 255.0 blue:25.0 / 255.0 alpha:1.0];
    self.view.backgroundColor = bg;

    uint32_t abi = muse_fascon_core_abi_version();
    NSString *initialSelfTest = MuseFasconRunSelfTestJson();
    NSString *escapedSelfTest = MuseJsonStringLiteral(initialSelfTest);

    NSString *bridgeJs = [NSString stringWithFormat:
        @"(function(){\n"
        @"  var _seq = 0, _pending = {};\n"
        @"  window.__museFasconResolve = function(id, val){\n"
        @"    var fn = _pending[id]; if (fn) { delete _pending[id]; fn(val); }\n"
        @"  };\n"
        @"  window.MuseFasconNative = {\n"
        @"    isAvailable: function(){ return true; },\n"
        @"    getAbiVersion: function(){ return %u; },\n"
        @"    getPlatform: function(){ return 'ios-arm64'; },\n"
        @"    getLoadError: function(){ return ''; },\n"
        @"    runSelfTestJson: function(){ return %@; },\n"
        @"    sha3HexAsync: function(text){\n"
        @"      return new Promise(function(resolve){\n"
        @"        var id = ++_seq; _pending[id] = resolve;\n"
        @"        window.webkit.messageHandlers.museFascon.postMessage({op:'sha3', id:id, text:String(text||'')});\n"
        @"      });\n"
        @"    },\n"
        @"    runSelfTestAsync: function(){\n"
        @"      return new Promise(function(resolve){\n"
        @"        var id = ++_seq; _pending[id] = resolve;\n"
        @"        window.webkit.messageHandlers.museFascon.postMessage({op:'selftest', id:id});\n"
        @"      });\n"
        @"    }\n"
        @"  };\n"
        @"})();\n",
        abi,
        escapedSelfTest
    ];

    WKUserContentController *ucc = [[WKUserContentController alloc] init];
    [ucc addScriptMessageHandler:self name:@"museFascon"];
    WKUserScript *script = [[WKUserScript alloc] initWithSource:bridgeJs
                                                  injectionTime:WKUserScriptInjectionTimeAtDocumentStart
                                               forMainFrameOnly:YES];
    [ucc addUserScript:script];

    WKWebViewConfiguration *config = [[WKWebViewConfiguration alloc] init];
    config.userContentController = ucc;
    config.allowsInlineMediaPlayback = YES;

    self.webView = [[WKWebView alloc] initWithFrame:self.view.bounds configuration:config];
    self.webView.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    self.webView.opaque = NO;
    self.webView.backgroundColor = bg;
    self.webView.scrollView.backgroundColor = bg;
    self.webView.scrollView.contentInsetAdjustmentBehavior = UIScrollViewContentInsetAdjustmentAutomatic;
    [self.view addSubview:self.webView];

    NSURL *indexUrl = [[NSBundle mainBundle] URLForResource:@"index" withExtension:@"html" subdirectory:@"www"];
    if (indexUrl) {
        NSURL *wwwDir = [indexUrl URLByDeletingLastPathComponent];
        [self.webView loadFileURL:indexUrl allowingReadAccessToURL:wwwDir];
    }
}

- (void)userContentController:(WKUserContentController *)userContentController
      didReceiveScriptMessage:(WKScriptMessage *)message {
    (void)userContentController;
    if (![message.name isEqualToString:@"museFascon"] || ![message.body isKindOfClass:[NSDictionary class]]) {
        return;
    }
    NSDictionary *body = (NSDictionary *)message.body;
    NSString *op = [body[@"op"] isKindOfClass:[NSString class]] ? body[@"op"] : @"";
    NSNumber *reqId = [body[@"id"] isKindOfClass:[NSNumber class]] ? body[@"id"] : @0;

    NSString *result = @"";
    if ([op isEqualToString:@"sha3"]) {
        NSString *text = [body[@"text"] isKindOfClass:[NSString class]] ? body[@"text"] : @"";
        result = MuseFasconSha3Hex(text);
    } else if ([op isEqualToString:@"selftest"]) {
        result = MuseFasconRunSelfTestJson();
    }

    NSString *js = [NSString stringWithFormat:@"window.__museFasconResolve(%ld, %@);",
                    (long)reqId.integerValue,
                    MuseJsonStringLiteral(result)];
    dispatch_async(dispatch_get_main_queue(), ^{
        [self.webView evaluateJavaScript:js completionHandler:nil];
    });
}

@end

@interface MuseAppDelegate : UIResponder <UIApplicationDelegate>
@property (nonatomic, strong) UIWindow *window;
@end

@implementation MuseAppDelegate

- (BOOL)application:(UIApplication *)application didFinishLaunchingWithOptions:(NSDictionary *)launchOptions {
    (void)application;
    (void)launchOptions;
    self.window = [[UIWindow alloc] initWithFrame:[UIScreen mainScreen].bounds];
    self.window.rootViewController = [[MuseRootViewController alloc] init];
    [self.window makeKeyAndVisible];
    return YES;
}

@end

int main(int argc, char *argv[]) {
    @autoreleasepool {
        return UIApplicationMain(argc, argv, nil, NSStringFromClass([MuseAppDelegate class]));
    }
}
