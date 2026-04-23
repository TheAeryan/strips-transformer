

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(on b1 b4)
(on b2 b3)
(on b3 b5)
(on b4 b6)
(ontable b5)
(on b6 b7)
(on b7 b2)
(clear b1)
)

(:goal
(and
(on b1 b6)
(on b2 b1)
(on b4 b5)
(on b5 b2))
)
)


