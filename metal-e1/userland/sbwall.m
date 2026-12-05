/*
 * sbwall.m: Lightweight native arm64e wallpaper stand-in for SpringBoard on iOS 27
 * when PosterBoard has not completed migration yet.
 * Compiled into /redwood/lib/libredwood-sb.dylib.
 */
#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <QuartzCore/QuartzCore.h>
#include <stdio.h>

static const NSInteger kSBWallTag = 0x5342574C; /* 'SBWL' */
static BOOL gInstalled = NO;

static UIView *sbwall_make_view(CGRect bounds) {
    UIView *v = [[UIView alloc] initWithFrame:bounds];
    v.tag = kSBWallTag;
    v.userInteractionEnabled = NO;
    v.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;

    UIImage *img = [UIImage imageWithContentsOfFile:@"/redwood/wallpaper.png"];
    if (img) {
        UIImageView *iv = [[UIImageView alloc] initWithFrame:bounds];
        iv.image = img;
        iv.contentMode = UIViewContentModeScaleAspectFill;
        iv.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
        [v addSubview:iv];
        return v;
    }

    CAGradientLayer *g = [CAGradientLayer layer];
    g.frame = bounds;
    g.colors = @[
        (id)[UIColor colorWithRed:0.05 green:0.12 blue:0.32 alpha:1.0].CGColor,
        (id)[UIColor colorWithRed:0.08 green:0.28 blue:0.55 alpha:1.0].CGColor,
        (id)[UIColor colorWithRed:0.16 green:0.46 blue:0.68 alpha:1.0].CGColor,
        (id)[UIColor colorWithRed:0.07 green:0.18 blue:0.38 alpha:1.0].CGColor,
    ];
    g.locations = @[@0.0, @0.38, @0.72, @1.0];
    g.startPoint = CGPointMake(0.15, 0.0);
    g.endPoint = CGPointMake(0.85, 1.0);
    [v.layer insertSublayer:g atIndex:0];
    return v;
}

static void sbwall_try_install(void) {
    UIApplication *app = [UIApplication sharedApplication];
    if (!app) return;

    NSMutableArray<UIWindow *> *all = [NSMutableArray array];
    if (@available(iOS 13.0, *)) {
        for (UIScene *s in app.connectedScenes) {
            if ([s isKindOfClass:[UIWindowScene class]]) {
                UIWindowScene *ws = (UIWindowScene *)s;
                if (ws.windows.count) [all addObjectsFromArray:ws.windows];
            }
        }
    }
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    if (all.count == 0 && app.windows.count) {
        [all addObjectsFromArray:app.windows];
    }
#pragma clang diagnostic pop
    if (all.count == 0) return;

    UIWindow *target = nil;
    for (UIWindow *w in all) {
        NSString *cls = NSStringFromClass([w class]);
        if ([cls rangeOfString:@"Wallpaper" options:NSCaseInsensitiveSearch].location != NSNotFound) {
            target = w;
            break;
        }
    }
    if (!target) {
        for (UIWindow *w in all) {
            if (!w.hidden && w.bounds.size.width >= 300 && w.bounds.size.height >= 500) {
                if (!target || w.windowLevel < target.windowLevel) {
                    target = w;
                }
            }
        }
    }
    if (!target) return;

    UIView *existing = [target viewWithTag:kSBWallTag];
    if (existing) {
        if (!CGRectEqualToRect(existing.frame, target.bounds)) {
            existing.frame = target.bounds;
            for (CALayer *l in existing.layer.sublayers) {
                l.frame = existing.bounds;
            }
        }
        [target sendSubviewToBack:existing];
        return;
    }

    UIView *wall = sbwall_make_view(target.bounds);
    [target insertSubview:wall atIndex:0];
    target.hidden = NO;
    gInstalled = YES;
    fprintf(stderr, "sbwall: installed wallpaper in %s (level=%.1f, %.0fx%.0f)\n",
            [NSStringFromClass([target class]) UTF8String],
            (double)target.windowLevel,
            (double)target.bounds.size.width,
            (double)target.bounds.size.height);
}

__attribute__((constructor))
static void sbwall_init(void) {
    const char *prog = getprogname();
    if (!prog || strcmp(prog, "SpringBoard") != 0) return;
    fprintf(stderr, "sbwall: loaded in SpringBoard (arm64e)\n");

    dispatch_async(dispatch_get_main_queue(), ^{
        [NSTimer scheduledTimerWithTimeInterval:3.0 repeats:YES block:^(NSTimer * _Nonnull timer) {
            (void)timer;
            sbwall_try_install();
        }];
    });
}
