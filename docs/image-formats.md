# Image formats and what happens to them

Every image is opened with Pillow and converted to 8-bit RGB (for the colour
and CNN-based properties) and to 8-bit greyscale (for the others). The
conversion follows Pillow's rules, exactly as in earlier versions of the
toolbox. For ordinary 8-bit JPEG, PNG and TIFF files there is nothing to keep
in mind. For other files:

| File | What happens | Consequence |
|---|---|---|
| Formats other than JPEG, PNG, TIFF, BMP, WebP | Not decoded, even if the file name ends in `.png` or `.jpg`; the row reports that the image could not be processed. | Convert such files first. |
| Greyscale image | Converted to RGB with three equal channels. | Colour properties are computed but carry no information; the column `gray_scale` is 1. |
| Transparency (RGBA, LA) | The alpha channel is dropped, not blended with a background. | Fully transparent areas keep whatever colour is stored in them. Flatten such images first. |
| CMYK JPEG | Converted with Pillow's simple formula, without colour management. | Colours differ from what a colour-managed viewer shows. Convert to sRGB first. |
| Embedded colour profile (ICC) | The profile is ignored; the column `external_color_profile_found` is 1. | Make sure all images of a study use the same profile. |
| 16-bit, 32-bit integer or float images | Values above 255 are clipped, not rescaled. | The image is mostly white and **its QIP values are meaningless.** The toolbox warns about such files. Convert them to 8 bit first. |
| Animated or multi-page files | Only the first frame is used. | |
| Very large images | Rejected above the pixel limit (default 200 million pixels, `AT_MAX_IMAGE_PIXELS`). | |
| Very small images | Some properties need a minimum size and fail for images of a few pixels; the row then reports that the image could not be processed. | |
| Images smaller than a property's working size | Upscaled for that property; the column `upscaled` is 1. | Interpret those values with care. |

## Uniform and strictly periodic images

Edge-orientation entropy keeps the 10,000 strongest edge pixels and compares
them pairwise. In an image that is completely uniform, or strictly periodic,
many pixels have exactly the same edge strength, all of them are kept, and the
computation can take minutes for a single image (a uniform 200x250 image:
about 70 s). The result for a uniform image is not meaningful either. Remove
such images from a batch, or deselect the edge-orientation properties for
them.
