"""Entry point for the public Umeko application-worker SDK."""
from umeko_plugin_sdk import Plugin, PluginError
from .service import Service
from .reader_ipc import ReaderLaunch


class Morning(Plugin):
    def __init__(self, context):
        super().__init__(context)
        self.reader = None
        self.service = Service(context.state_dir, publish=self.updated)
        self.reader = ReaderLaunch(context, self.service)

    def updated(self, data):
        self.context.publish('morning.updated', data)
        if self.reader:
            self.reader.publish(data)

    def handle(self, method, arguments):
        try:
            if method == 'reader.open':
                if arguments:
                    raise ValueError('打开阅读器不接收路径或命令')
                return self.reader.open()
            result = self.service.call(method, arguments)
            if method == 'settings.get' or method == 'settings.save':
                result['capabilities']['reader'] = self.reader.available()
            return result
        except (OSError, TypeError, ValueError) as error:
            raise PluginError(str(error)) from error

    def close(self):
        self.reader.stop.set()
        self.service.close()
        super().close()
        launch = self.reader.session
        if launch is not None:
            launch.join(timeout=.25)


def create_plugin(context):
    return Morning(context)
