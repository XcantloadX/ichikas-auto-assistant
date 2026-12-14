from kotonebot import device, task, Loop, action, sleep, logging

from iaa.definitions.enums import LinkAccountOptions
from iaa.definitions.consts import package_name as get_package_name
from kotonebot.app.progress import MessageRef

from iaa.context import conf, task_reporter, server
from . import R
from .common import go_home

logger = logging.getLogger(__name__)

@action('登录', screenshot_mode='manual')
def login(link_account: LinkAccountOptions):
    """执行登录流程。
    
    :param link_account: 账号引继方式，目前支持 'google' / 'google_play'
    """
    d = device.of_android()
    if link_account == 'google_play':
        logger.info('Linking with Google Play account...')
        for _ in Loop(interval=3):
            if R.Login.TextLinkFinished.find():
                logger.debug('Link finished')
                logger.info('Login finished')
                break
            if R.Login.ButtonLink.try_click():
                logger.debug('Clicked 連携')
            elif R.Login.ButtonIconLink.try_click():
                logger.debug('Clicked データ引き継ぎ')
            elif link_account == 'google_play' and R.Login.ButtonLinkByGooglePlay.try_click():
                logger.debug('Clicked GooglePlayで連携')
            elif R.Login.ButtonMenu.try_click():
                logger.debug('Clicked 右上角菜单按钮')
    elif link_account == 'google':
        logger.info('Linking with Google account...')
        for _ in Loop(interval=3):
            # 判断是否弹出 Google 登录界面
            activity = d.commands.adb_shell('dumpsys activity activities | grep ResumedActivity')
            if 'com.google.android.gms/.auth.api.credentials.assistedsignin.ui.GoogleSignInActivity' in activity:
                logger.debug('Google login screen detected')
                # 先按下箭头，再按上箭头，再按 ENTER，选择第一个账号进行登录
                d.commands.adb_shell('input keyevent 20')  # DOWN
                sleep(0.3)
                d.commands.adb_shell('input keyevent 19')  # UP
                sleep(0.3)
                d.commands.adb_shell('input keyevent 66')  # ENTER
                logger.debug('Sent key events to select Google account')
                continue

            if R.Login.TextLinkFinished.find():
                logger.debug('Link finished')
                logger.info('Login finished')
                break
            if R.Login.ButtonLink.try_click():
                logger.debug('Clicked 連携')
            elif R.Login.ButtonIconLink.try_click():
                logger.debug('Clicked データ引き継ぎ')
            elif link_account == 'google' and R.Login.ButtonLinkByGoogle.try_click():
                logger.debug('Clicked Googleで連携')
            elif R.Login.ButtonMenu.try_click():
                logger.debug('Clicked 右上角菜单按钮')

def _cn_login():
    d = device.android()
    activity = d.adb_shell('dumpsys activity activities | grep ResumedActivity')
    # 判断是否弹出国服登录界面
    if server() == 'cn' and 'com.hermes.mk/com.bytedance.ttgame.sdk.module.account.login.ui.LoginActivity' in activity:
        # Tab x 3, Enter
        logger.debug('ZXGN login screen detected')
        d.adb_shell('input keyevent 61')  # TAB
        sleep(0.3)
        d.adb_shell('input keyevent 61')  # TAB
        sleep(0.3)
        d.adb_shell('input keyevent 61')  # TAB
        sleep(0.3)
        d.adb_shell('input keyevent 66')  # ENTER
        logger.debug('Sent key events to select ZXGN account')


@task('启动游戏', screenshot_mode='manual')
def start_game():
    rep = task_reporter()

    # PlayCover：游戏已由 lifecycle 负责启动，直接等横屏后回主页
    from kotonebot.client.device import MacOSDevice
    if isinstance(device._device, MacOSDevice):
        while device.detect_orientation() != 'landscape':
            sleep(3)
        go_home(check_alive=True)
        return

    d = device.of_android()
    package_name = get_package_name()
    while d.detect_orientation() != 'landscape':
        sleep(3)
    if d.current_package() != package_name:
        use_scrcpy_with_virtual_display = (
            type(d.screenshotable).__name__ == 'ScrcpyImpl'
            and conf().device.scrcpy_virtual_display
        )
        if not use_scrcpy_with_virtual_display:
            logger.info('Not at game. Launching...')
            d.launch_app(package_name)

        # 检查是否需要登录
        link_account = conf().game.link_account
        if server() == 'jp' and link_account != 'no':
            rep.message(MessageRef('literal', {'zh_CN': f'通过 {link_account} 进行引继', 'en_US': f'Transferring with {link_account}'}))
            login(link_account)

        go_home(
            check_alive=True,
            extra_callback=_cn_login if server() == 'cn' else None
        )
    else:
        logger.info('Already at game.')
        go_home(
            check_alive=True,
            extra_callback=_cn_login if server() == 'cn' else None
        )
    
