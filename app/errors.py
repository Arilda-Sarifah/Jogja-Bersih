class AppError(Exception):
    """Kesalahan aturan aplikasi yang pesannya aman ditampilkan ke pengguna."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status
