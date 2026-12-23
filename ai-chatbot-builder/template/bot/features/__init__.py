"""기능 목록 - 새 기능은 이 폴더에 파일을 하나 만들고 (FEATURE = Feature(...)) 아래 목록에 더한다.

순서는 "어떤 걸 도와드릴까요?" 버튼 순서다 (앞 4개). config.DEFAULT_FEATURE는 이 안에 있어야 한다.
"""

from bot.features import booking, rag

FEATURES = {f.name: f for f in (rag.FEATURE, booking.FEATURE)}
