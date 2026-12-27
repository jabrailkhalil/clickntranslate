"""Small nonblank screenshots for mocked cloud responses."""
from PIL import Image


def sample_image(size):
    image = Image.new('RGB', size, 'white')
    image.paste('black', (1, 1, 3, 5))
    return image
