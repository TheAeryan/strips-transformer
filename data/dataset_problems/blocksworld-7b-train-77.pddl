

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(ontable b1)
(ontable b2)
(on b3 b5)
(on b4 b1)
(on b5 b2)
(on b6 b4)
(on b7 b3)
(clear b6)
(clear b7)
)

(:goal
(and
(on b2 b6)
(on b4 b2)
(on b5 b3)
(on b6 b5)
(on b7 b4))
)
)


